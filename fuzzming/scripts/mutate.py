#!/usr/bin/env python3
"""Per-round mutation check: does the invariant suite notice small deliberate bugs?

Usage:
  mutate.py <workspace> <path/to/Contract.sol> [--new N] [--jobs J] [--runs R] [--depth D]
            [--skip-baseline] [--accept LINE ...]

Called after every passing round. Each call:
  1. re-runs the survivors from earlier rounds (did the new invariants fix them?)
  2. tests N NEW mutants not tried before (default 6), so coverage of mutants grows each round
State is kept in <workspace>/.fuzzming/<Contract>/mutation_state.json.
Each mutant (ONE small change, e.g. >= -> >, += -> -=, drop a require) runs in its own copy under
.fuzzming/mutants/, in parallel, with forge --fail-fast. Your real files are never modified.

  KILLED    an invariant failed  -> the suite can see this bug
  SURVIVED  all tests passed     -> the suite is blind to this bug (write an invariant for it)
  UNCOVERED the mutated line never ran in the last coverage report -> fix coverage first
  SKIPPED   mutant did not compile
  ACCEPTED  you justified it as an equivalent mutant (--accept LINE); never re-run
"""
import argparse, concurrent.futures as cf, json, os, re, shutil, subprocess, sys

OPS = [  # (regex, replacement, label, priority: lower = more valuable)
    (r'\+=', '-=', '+= -> -=', 1),
    (r'(?<![=!<>])-=', '+=', '-= -> +=', 1),
    (r'(?<![<>=!])<=(?!=)', '<', '<= -> <', 0),
    (r'(?<![<>=!-])<(?![<=])', '<=', '< -> <=', 0),
    (r'(?<![<>=!-])>=(?!=)', '>', '>= -> >', 0),
    (r'(?<![<>=!-])>(?![>=])', '>=', '> -> >=', 0),
    (r'==', '!=', '== -> !=', 1),
    (r'!=', '==', '!= -> ==', 1),
    (r'&&', '||', '&& -> ||', 1),
    (r'\|\|', '&&', '|| -> &&', 1),
    (r'(?<![+\-=*/%<>!&|^])\+(?![+=])', '-', '+ -> -', 2),
    (r'(?<![+\-=*/%<>!&|^])-(?![-=>])', '+', '- -> +', 2),
]
IGNORE = ('.git', 'out', 'cache', 'lib', 'node_modules', '.fuzzming', 'broadcast')


STAT_RE = re.compile(r'\|\s*\S+\s*\|\s*(\w+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*\d+\s*\|')


def parse_stats(text):
    """{handler_function: (calls, reverts)} from forge's invariant call table."""
    return {m.group(1): (int(m.group(2)), int(m.group(3))) for m in STAT_RE.finditer(text or '')}


def line_hits(ws, target):
    """{line: execution count} from the last coverage report, or None."""
    name = os.path.splitext(os.path.basename(target))[0]
    p = os.path.join(ws, '.fuzzming', name, 'lcov.info')
    if not os.path.exists(p):
        return None
    cur, hits = None, {}
    for l in open(p):
        l = l.strip()
        if l.startswith('SF:'):
            cur = l[3:]
        elif l.startswith('DA:') and cur and cur.endswith(target.lstrip('./')):
            n, h = l[3:].split(',')[:2]
            hits[int(n)] = int(h)
    return hits


def declared_names(src):
    """Public state variables and function names declared in the target."""
    names = set(re.findall(r'\bpublic\s+(?:immutable\s+|constant\s+)?(\w+)\s*[;=]', src))
    names |= set(re.findall(r'\bfunction\s+(\w+)', src))
    names |= set(re.findall(r'^\s*(?:uint\d*|int\d*|address|bool|bytes\d*|mapping\([^;]*\))\s+(?:public\s+|private\s+|internal\s+)?(\w+)\s*[;=]', src, re.M))
    return names


def invariant_refs(ws, name):
    """{invariant_function: body_text} from the generated InvariantTest files."""
    out = {}
    d = os.path.join(ws, 'test', 'fuzzming', name)
    if not os.path.isdir(d):
        return out
    for fn in os.listdir(d):
        if 'InvariantTest' not in fn:
            continue
        txt = open(os.path.join(d, fn)).read()
        for m in re.finditer(r'function\s+(invariant_\w+)\s*\([^)]*\)[^{]*\{', txt):
            depth, i = 1, m.end()
            while i < len(txt) and depth:
                depth += (txt[i] == '{') - (txt[i] == '}')
                i += 1
            out[m.group(1)] = txt[m.end():i]
    return out


def candidates(src):
    lines, out, in_block = src.split('\n'), [], False
    for i, line in enumerate(lines):
        s = line.strip()
        if in_block:
            in_block = '*/' not in s
            continue
        if s.startswith('/*'):
            in_block = '*/' not in s
            continue
        if not s or s.startswith(('//', 'pragma', 'import', '*', 'event', 'error')):
            continue
        code = line.split('//')[0]
        if re.match(r'\s*require\(', code) and code.rstrip().endswith(';'):
            out.append((i, line.replace(code.strip(), '// MUTATED: require removed'), 'remove require', 0))
        for rx, rep, label, prio in OPS:
            if '"' in code and label.startswith(('+ ', '- ')):
                continue
            m = re.search(rx, code)
            if m:
                out.append((i, code[:m.start()] + rep + code[m.end():] + line[len(code):], label, prio))
    return out


def pick(cands, n):
    """Deterministic sample: best-priority operators first, spread over the file."""
    cands = sorted(cands, key=lambda c: (c[3], c[0]))
    if len(cands) <= n:
        return sorted(cands, key=lambda c: c[0])
    step = len(cands) / n
    return sorted((cands[int(k * step)] for k in range(n)), key=lambda c: c[0])


def uncovered_lines(ws, target):
    """Lines with zero hits in .fuzzming/<Contract>/lcov.info, if a coverage report exists."""
    name = os.path.splitext(os.path.basename(target))[0]
    p = os.path.join(ws, '.fuzzming', name, 'lcov.info')
    if not os.path.exists(p):
        return None
    cur, zero = None, set()
    for l in open(p):
        l = l.strip()
        if l.startswith('SF:'):
            cur = l[3:]
        elif l.startswith('DA:') and cur and cur.endswith(target.lstrip('./')):
            n, h = l[3:].split(',')[:2]
            if int(h) == 0:
                zero.add(int(n))
    return zero


def make_copy(ws, dst):
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(ws, dst, ignore=shutil.ignore_patterns(*IGNORE), symlinks=True)
    for d in ('lib', 'node_modules'):
        if os.path.exists(os.path.join(ws, d)):
            os.symlink(os.path.abspath(os.path.join(ws, d)), os.path.join(dst, d))
    # the generated tests live in test/fuzzming (copied above); fuzz artifacts are not needed


def run_one(ws, target, lines, mut, env, idx):
    ln, newline, label, _ = mut
    dst = os.path.join(ws, '.fuzzming', 'mutants', f'm{idx}')
    make_copy(ws, dst)
    mutated = lines[:]
    mutated[ln] = newline
    open(os.path.join(dst, target), 'w').write('\n'.join(mutated))
    def forge(*a):
        return subprocess.run(['forge', *a], cwd=dst, env=env, capture_output=True, text=True)
    if forge('build').returncode != 0:
        status, stats = 'SKIPPED', {}
    else:
        t = forge('test', '--fail-fast')
        status = 'KILLED' if t.returncode != 0 else 'SURVIVED'
        stats = parse_stats(t.stdout) if status == 'SURVIVED' else {}
    shutil.rmtree(dst, ignore_errors=True)
    return (status, ln + 1, label, lines[ln].strip(), stats)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('workspace'); ap.add_argument('target')
    ap.add_argument('--new', type=int, default=6, help='new mutants to try this round')
    ap.add_argument('--accept', type=int, nargs='*', default=[],
                    help='line numbers of survivors justified as equivalent mutants')
    ap.add_argument('--jobs', type=int, default=min(4, os.cpu_count() or 2))
    ap.add_argument('--runs', type=int); ap.add_argument('--depth', type=int)
    ap.add_argument('--skip-baseline', action='store_true',
                    help='the suite was just run green; do not re-verify')
    a = ap.parse_args()
    ws = os.path.abspath(a.workspace)
    runs = a.runs or 64
    depth = a.depth or 32
    env = dict(os.environ, FOUNDRY_PROFILE='fuzzming',
               FOUNDRY_INVARIANT_RUNS=str(runs), FOUNDRY_INVARIANT_DEPTH=str(depth))

    if not a.skip_baseline:
        base = subprocess.run(['forge', 'test'], cwd=ws, env=env, capture_output=True, text=True)
        if base.returncode != 0:
            print('ABORT: the suite does not pass on the unmodified contract. Fix that first.')
            sys.exit(2)

    src = open(os.path.join(ws, a.target)).read()
    lines = src.split('\n')
    name = os.path.splitext(os.path.basename(a.target))[0]
    sp = os.path.join(ws, '.fuzzming', name, 'mutation_state.json')
    os.makedirs(os.path.dirname(sp), exist_ok=True)
    state = json.load(open(sp)) if os.path.exists(sp) else {}

    def key(m):
        return f'{m[0] + 1}|{m[2]}|{lines[m[0]].strip()}'

    zero = uncovered_lines(ws, a.target)
    cands = candidates(src)
    for m in cands:                       # user-accepted equivalent mutants
        if m[0] + 1 in a.accept and state.get(key(m)) == 'SURVIVED':
            state[key(m)] = 'ACCEPTED'
    live = [c for c in cands if not (zero and c[0] + 1 in zero)]
    uncovered = [c for c in cands if zero and c[0] + 1 in zero]
    recheck = [c for c in live if state.get(key(c)) == 'SURVIVED']
    fresh = [c for c in live if key(c) not in state]
    picked = recheck + pick(fresh, a.new)
    if not picked:
        print('MUTATION: nothing left to test.')
    base_stats = {}
    fo = os.path.join(ws, '.fuzzming', name, 'fuzz_output.txt')
    if os.path.exists(fo):
        base_stats = parse_stats(open(fo).read())
    mut_stats = {}
    results = []
    with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        futs = [ex.submit(run_one, ws, a.target, lines, m, env, i) for i, m in enumerate(picked)]
        for m, f in zip(picked, futs):
            r = f.result(); results.append(r)
            mut_stats[key(m)] = r[4]
            if r[0] in ('KILLED', 'SURVIVED', 'SKIPPED'):
                state[key(m)] = r[0]
            tag = 're-check' if m in recheck else 'new'
            print(f'{r[0]:9} line {r[1]}: {r[2]:15} [{tag}] | {r[3]}', flush=True)
    shutil.rmtree(os.path.join(ws, '.fuzzming', 'mutants'), ignore_errors=True)
    json.dump(state, open(sp, 'w'), indent=1)

    # cumulative view over every mutant tried so far
    vals = [state.get(key(c)) for c in cands if state.get(key(c))]
    killed = vals.count('KILLED'); surv = vals.count('SURVIVED'); acc = vals.count('ACCEPTED')
    left = len([c for c in live if key(c) not in state])
    print(f'\nMUTATION (cumulative): {killed} killed, {surv} survivors, {acc} accepted, '
          f'{left} not yet tried, {len({c[0] for c in uncovered})} uncovered line(s)')
    hits, names, invs = line_hits(ws, a.target), declared_names(src), invariant_refs(ws, name)
    for c in cands:
        if state.get(key(c)) == 'SURVIVED':
            text = lines[c[0]].strip()
            print(f'\n  NOT CAUGHT: line {c[0] + 1} of {a.target} ({c[2]})')
            print(f'    original: {text}')
            print(f'    changed to: {c[1].strip()}')
            print('    All invariants still PASSED with this change, so this bug would not be detected.')
            if hits is not None:
                print(f'    executed: {hits.get(c[0] + 1, "n/a")} times in the last coverage run')
            body_text = re.sub(r'\bfunction\s+\w+', '', text)  # ignore the declaring function's own name
            touched = sorted({n for n in names if re.search(r'\b' + re.escape(n) + r'\b', body_text)})
            if touched:
                parts = []
                for n in touched:
                    who = sorted(f for f, body in invs.items() if re.search(r'\b' + re.escape(n) + r'\b', body))
                    parts.append(f'{n} -> ' + (', '.join(who) if who else 'no invariant'))
                print('    names on this line and the invariants that mention them: ' + '; '.join(parts))
            ms = mut_stats.get(key(c))
            if ms:
                diffs = []
                for h, (calls, rev) in sorted(ms.items()):
                    bc, br = base_stats.get(h, (None, None))
                    if rev > 0 or (br or 0) > 0:
                        diffs.append(f'{h}: reverts {br if br is not None else "?"}/{bc if bc is not None else "?"} calls originally, {rev}/{calls} with this change')
                print('    handler reverts: ' + ('; '.join(diffs) if diffs else 'none, before or after the change'))
    if uncovered:
        ls = sorted({c[0] + 1 for c in uncovered})
        print(f'  UNCOVERED (not mutated): lines {", ".join(map(str, ls))} -> add handlers that reach them.')
    if surv:
        print('\nACTION REQUIRED. Each NOT CAUGHT item above is a bug we deliberately inserted that your '
              'tests did not detect. For each one:\n'
              '  1. Look at the original and changed lines and ask what observable behaviour the change breaks.\n'
              '  2. Find out WHY no invariant failed. Use the measurements under it (how often the line ran, '
              'which invariants mention the names on it, handler reverts before/after) and the code of the '
              'handler and invariants. Decide the cause yourself; the measurements are facts, not conclusions.\n'
              '  3. Fix the tests (handler reach, ghost state, missing or weak invariant) so this change makes a '
              'test fail, then run the next round to confirm it is KILLED.\n'
              '  4. Only if the change has no observable effect (equivalent mutant): explain why, then run '
              'mutate.py with --accept <line>.')
    print('(your files were not modified)')


if __name__ == '__main__':
    main()
