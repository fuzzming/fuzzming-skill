#!/usr/bin/env python3
"""Helper for the FuzzMing agent-handoff protocol (files in <workspace>/.fuzzming/agent_llm/).

  handoff.py pending <workspace>                 list request ids that have no response yet
  handoff.py show    <workspace> <id> [--out F]  print (or write) the request as plain text
  handoff.py respond <workspace> <id> <file|->   answer request <id> with the contents of a file / stdin
  handoff.py decline <workspace> <id> <reason>   tell FuzzMing this request cannot be answered

`respond` writes atomically (temp file, then rename), as FuzzMing requires.
"""
import json, os, re, sys

def d(ws):
    return os.path.join(ws, '.fuzzming', 'agent_llm')

def ids(ws):
    out = []
    if os.path.isdir(d(ws)):
        for f in sorted(os.listdir(d(ws))):
            m = re.fullmatch(r'request-(\d+)\.json', f)
            if m:
                out.append(m.group(1))
    return out

def answered(ws, i):
    return any(os.path.exists(os.path.join(d(ws), f'response-{i}.{e}')) for e in ('txt', 'error'))

def load(ws, i):
    return json.load(open(os.path.join(d(ws), f'request-{i}.json')))

def atomic_write(path, text):
    tmp = path + '.tmp'
    open(tmp, 'w').write(text)
    os.replace(tmp, path)

def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    cmd, ws = sys.argv[1], sys.argv[2]
    if cmd == 'pending':
        for i in ids(ws):
            if not answered(ws, i):
                print(i)
    elif cmd == 'show':
        i = sys.argv[3].zfill(4)
        r = load(ws, i)
        text = (f"=== SYSTEM PROMPT ===\n{r['system']}\n\n=== USER PROMPT ===\n{r['user']}\n")
        if '--out' in sys.argv:
            open(sys.argv[sys.argv.index('--out') + 1], 'w').write(text)
        else:
            print(text)
    elif cmd == 'respond':
        i = sys.argv[3].zfill(4)
        src = sys.argv[4]
        text = sys.stdin.read() if src == '-' else open(src).read()
        if '{' not in text:
            sys.exit('refusing: the reply contains no JSON object')
        if answered(ws, i):
            sys.exit(f'request {i} is already answered')
        atomic_write(os.path.join(d(ws), f'response-{i}.txt'), text)
        print(f'answered {i}')
    elif cmd == 'decline':
        i = sys.argv[3].zfill(4)
        atomic_write(os.path.join(d(ws), f'response-{i}.error'), ' '.join(sys.argv[4:]) or 'declined')
        print(f'declined {i}')
    else:
        sys.exit(__doc__)

if __name__ == '__main__':
    main()
