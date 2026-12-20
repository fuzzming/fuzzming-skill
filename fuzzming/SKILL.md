---
name: fuzzming
description: Find bugs in Solidity smart contracts by writing and iterating Foundry invariant tests (handler + invariants), round after round, using fuzz output and coverage gaps as feedback. Use when asked to fuzz, audit, find bugs in, or write invariant tests for a Solidity contract in a Foundry project. Also covers running the FuzzMing CLI.
---

# FuzzMing: LLM-driven invariant fuzzing for Solidity + Foundry

You are the "LLM" in FuzzMing's loop. Write a Handler and an InvariantTest, run them with forge, read the failures and coverage, then patch and repeat. Keep going until coverage is full and no mutation survivors remain, or the round budget runs out. A bug does **not** end the session.

## Prerequisites
- A Foundry project (`foundry.toml`, `forge` on PATH, `forge-std` installed in `lib/`). Check: `forge --version`.
- Target contract path(s), e.g. `src/Vault.sol`. If the user did not name one, ask which.
- Round budget: default 5 rounds per contract unless told otherwise.

## Workflow (per target contract `C`)

**Setup (once).** Run `scripts/setup_profile.sh <workspace>`. It adds `[profile.fuzzming]` (with `test = "test/fuzzming"`) and `[profile.coverage]` to `foundry.toml` without touching other sections. Generated files go in `test/fuzzming/C/`; the user's own tests are never touched.

**Round 1: analyse, then generate.**
1. Read the target source fully, including imported dependencies. Follow `references/analysis-checklist.md` and write the findings as a short list before coding.
2. Write `test/fuzzming/C/CHandler.sol` and `test/fuzzming/C/CInvariantTest.sol` from `templates/`. Obey every rule in `references/design-rules.md`; most wasted rounds come from breaking them.
3. Run `FUZZMING_TARGET=src/C.sol scripts/run_round.sh <workspace> C`.

**Read the result** (the script prints one of these):
| Outcome | Action |
|---|---|
| `COMPILE_ERROR` | Fix exactly what the compiler says; do not redesign. Next round. |
| `DEV_TEST_FAILED` (non-invariant failure, e.g. setUp revert) | Fix setUp/handler. Next round. |
| `INVARIANT_FAILED` | Triage (below). Record real bugs, remove or fix the invariant, continue. |
| `PASSED` + coverage gaps or mutation survivors | Add handlers/invariants that reach the uncovered lines and catch each survivor. Next round. |
| `PASSED` + full coverage twice in a row + no unjustified survivors | Stop. |

**Triage a failing invariant.** Decide: real bug or false positive?
- Replay the shrunk call sequence mentally against the source. Does the contract really violate the property?
- False positive causes: invariant false at t=0, ghost state not initialised, handler allowing inputs the target `require`s against, wrong actor/caller, tx.origin. Fix the test, not the contract.
- Real bug: record it (name, root cause, call sequence, severity), then **strip that invariant** from the next round so it cannot mask others. Do not write another invariant for the same root cause; target a different one.
- One entry per unique invariant name, however many rounds it fires.

**Round 2+: patch, don't rewrite.** Apply minimal edits to the existing files. From round 2, before editing, re-read the fuzz output and list which root causes are already confirmed and which independent properties remain untested.

Note: `require`-failure branches that the handler deliberately avoids (rule: no try/catch, pre-check inputs) legitimately stay uncovered. Count "full coverage" as all lines plus all *reachable* branches.

**Mutation check (every passing round).** Coverage shows code *ran*, not that anything *checked* it. `run_round.sh` therefore runs `scripts/mutate.py` after every green round (it needs `FUZZMING_TARGET=src/C.sol`; `FUZZMING_MUTANTS=N` sets how many new mutants per round, default 6). It plants small bugs (`>=`→`>`, `+=`→`-=`, drop a `require`...) in isolated copies of the project, so your files are never touched, and reports:
- `KILLED`: an invariant noticed the bug. Good.
- `SURVIVED` (printed in detail as `NOT CAUGHT`): we inserted a bug and every invariant still passed. **This is your to-do list for the next round.**
- `UNCOVERED`: the line never ran. Add handlers that reach it first.
- `SKIPPED`: the mutant did not compile.

Each round it (1) re-runs the survivors from earlier rounds, so you see whether your new invariants fixed them, and (2) tries new mutants not tried before, so over several rounds the whole contract gets covered. State lives in `.fuzzming/<C>/mutation_state.json`. The summary line `MUTATION (cumulative)` shows killed / survivors / not-yet-tried.

Each `NOT CAUGHT` item shows the original line, the line we changed it to, and the statement that all invariants still passed. Below that are three **measurements** (facts from this run, not advice):
- `executed: N times`: how often the mutated line ran in the last coverage report.
- `names on this line and the invariants that mention them`: which state variables/functions appear on the line, and which `invariant_*` functions mention each (or `no invariant`).
- `handler reverts`: per handler, reverts/calls in the original run versus with the change applied.

**Every round, act on every `NOT CAUGHT` item the same way you act on coverage gaps.** The script ends with an ACTION REQUIRED block saying the same: ask what behaviour the change breaks, find out why no invariant failed, fix the tests, and confirm it becomes KILLED next round. Decide the cause yourself. How to read the numbers:
- `executed` is 0 or very small: the handler barely reaches this line. Fix reach first; no invariant can check code that does not run.
- A handler's reverts jump with the change (e.g. 0/12800 originally, 948/1013 with it): the broken contract is making that call revert, and reverts are tolerated, so the suite never saw a wrong *result*. The invariants do not check what the handler call was supposed to change, or the handler does not assert the call succeeded.
- A name on the line shows `no invariant`: no invariant mentions that variable. An invariant that reads it (directly or through a ghost comparison) is missing. A name that *is* mentioned by an invariant but the mutant still survives means that invariant does not constrain the changed behaviour; read the invariant.
- Reverts unchanged, line executed often, names mentioned by invariants: the invariants are too weak for this change, or the mutant is equivalent (same observable behaviour). Read the code and decide. If equivalent, justify it in the report and run `scripts/mutate.py <ws> src/C.sol --accept <line>` so it stops being re-run.
- A survivor may be bad luck at low fuzz power; check with `FOUNDRY_INVARIANT_RUNS=512` before writing tests.

**Stop** when: the round budget is spent, or coverage is 100% for 2 consecutive passing rounds **and** there are no unjustified survivors. If mutants are still `not yet tried` when you stop, say how many in the report. Never stop on the first bug.

## Final report
Print, per contract: rounds used, line/branch coverage, the final `MUTATION (cumulative)` line (killed / survivors / accepted / not yet tried) with each accepted survivor justified, a **property coverage** table, and each confirmed bug as:
`Name | severity | root cause | shrunk call sequence | the full invariant function (as a regression test)`.
Property coverage table: one row per finding from the round-1 analysis, with the invariant that guards it, or `UNGUARDED` if none. Unguarded rows are known false-negative risk; say so rather than hiding them.

State the limits honestly (see `references/limitations.md`): FuzzMing cannot see bugs with no observable behaviour difference, chain-specific constants, or multi-actor attacks. "No bugs found" is not "no bugs".

## Multiple contracts
Treat each as its own lane with its own `test/fuzzming/<C>/` folder, and run rounds for all of them with one `forge test`.

## Using the FuzzMing CLI instead (optional)
If the user wants the autonomous tool (needs Rust, Foundry and an LLM API key): `cargo install fuzzming`, then see `references/cli.md`. Use the workflow above by default; it needs no API key.

## Safety
- Only write inside `test/fuzzming/`, `.fuzzming/`, and the fuzzming sections of `foundry.toml`.
- Never put API keys in files or commands that get committed.
- Fuzzing is local and does not touch a network unless the target forks one.
