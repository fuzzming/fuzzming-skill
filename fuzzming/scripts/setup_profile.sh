#!/usr/bin/env bash
# Usage: setup_profile.sh [workspace=.] [runs=256] [depth=100]
# Adds/replaces [profile.fuzzming] and [profile.coverage] in foundry.toml; leaves everything else intact.
set -euo pipefail
ws="${1:-.}"; runs="${2:-256}"; depth="${3:-100}"
f="$ws/foundry.toml"
[ -f "$f" ] || printf '[profile.default]\nsrc = "src"\nout = "out"\nlibs = ["lib"]\n' > "$f"
python3 - "$f" "$runs" "$depth" <<'PY'
import re, sys
path, runs, depth = sys.argv[1], sys.argv[2], sys.argv[3]
txt = open(path).read()
# drop existing fuzzming/coverage sections (including sub-tables)
txt = re.sub(r'(?ms)^\[profile\.(fuzzming|coverage)(\.[^\]]+)?\]\n.*?(?=^\[|\Z)', '', txt).rstrip() + "\n"
txt += f'''
[profile.fuzzming]
test = "test/fuzzming"

[profile.fuzzming.invariant]
runs = {runs}
depth = {depth}
max_test_rejects = 65536
dictionary_weight = 80

[profile.coverage]
test = "test/fuzzming"

[profile.coverage.invariant]
runs = 256
depth = 50
'''
open(path, "w").write(txt)
PY
mkdir -p "$ws/test/fuzzming" "$ws/.fuzzming"
echo "foundry.toml patched ($f)"
