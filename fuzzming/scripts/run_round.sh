#!/usr/bin/env bash
# Usage: [FUZZMING_TARGET=src/C.sol] run_round.sh <workspace> <ContractName>
# With FUZZMING_TARGET set, a green round also runs the per-round mutation check.
# Runs one fuzzing round. Prints a verdict line then the details the agent needs.
#   VERDICT: COMPILE_ERROR | DEV_TEST_FAILED | INVARIANT_FAILED | PASSED
set -uo pipefail
ws="${1:-.}"; name="${2:?contract name required}"
out="$ws/.fuzzming/$name"; mkdir -p "$out"
cd "$ws"
export FOUNDRY_PROFILE=fuzzming

if ! forge build >"$out/build.txt" 2>&1; then
  echo "VERDICT: COMPILE_ERROR"; cat "$out/build.txt"; exit 0
fi

forge test >"$out/fuzz_output.txt" 2>&1
rc=$?
if grep -qE '^\s*\[FAIL' "$out/fuzz_output.txt"; then
  if grep -qE 'invariant_[A-Za-z0-9_]+\(\) \(runs:' "$out/fuzz_output.txt"; then
    echo "VERDICT: INVARIANT_FAILED"
  else
    echo "VERDICT: DEV_TEST_FAILED"
  fi
  # stop at forge's duplicate summary; drop passes and stack-trace boxes
  sed -n '/^Failing tests:/q;p' "$out/fuzz_output.txt" | grep -vE '^\s*\[PASS\]|^\s*[╭╰├│]'
  exit 0
fi

if [ $rc -ne 0 ]; then
  echo "VERDICT: DEV_TEST_FAILED"; tail -50 "$out/fuzz_output.txt"; exit 0
fi

echo "VERDICT: PASSED"
echo "All invariants passed."
# Coverage feedback
FOUNDRY_PROFILE=coverage forge coverage --report lcov --report-file "$out/lcov.info" >"$out/coverage.txt" 2>&1 || true
if [ -s "$out/lcov.info" ]; then
  python3 - "$out/lcov.info" "$name" <<'PY'
import sys, collections
lcov, name = sys.argv[1], sys.argv[2]
cur=None; lh=collections.defaultdict(dict); br=collections.defaultdict(dict)
for l in open(lcov):
    l=l.strip()
    if l.startswith("SF:"): cur=l[3:]
    elif l.startswith("DA:"): n,h=l[3:].split(",")[:2]; lh[cur][int(n)]=int(h)
    elif l.startswith("BRDA:"):
        n,_,b,t=l[5:].split(","); br[cur][(int(n),b)]=0 if t=="-" else int(t)
files=[f for f in lh if f"/{name}.sol" in "/"+f or f.endswith(f"{name}.sol")]
for f in files:
    tot=len(lh[f]); hit=sum(1 for v in lh[f].values() if v>0)
    print(f"COVERAGE {f}: lines {hit}/{tot} ({100*hit//max(tot,1)}%)")
    miss=sorted(n for n,v in lh[f].items() if v==0)
    if miss: print("  uncovered lines:", ", ".join(map(str,miss)))
    mb=sorted({n for (n,_),v in br[f].items() if v==0})
    if mb: print("  uncovered branches at lines:", ", ".join(map(str,mb)))
    if not miss and not mb: print("  FULL COVERAGE")
PY
else
  echo "COVERAGE unavailable (see $out/coverage.txt)"
fi

# Mutation check after every green round: re-checks earlier survivors + tries N new mutants
# (FUZZMING_MUTANTS, default 6). Skip with FUZZMING_NO_MUTATION=1.
if [ -z "${FUZZMING_NO_MUTATION:-}" ] && [ -n "${FUZZMING_TARGET:-}" ]; then
  echo
  python3 "$(dirname "$0")/mutate.py" "." "$FUZZMING_TARGET" --new "${FUZZMING_MUTANTS:-6}" --skip-baseline 2>&1
fi
