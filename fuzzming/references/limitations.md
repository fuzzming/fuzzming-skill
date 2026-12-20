# What invariant fuzzing cannot find

1. **No observable behavioural difference** (bug changes the path, not the result). Needs static analysis.
2. **Code that never executes under test**, e.g. `tx.origin`-gated paths (handled via the ghost + `vm.prank(a, a)` pattern, but narrow preconditions may still hide paths).
3. **Chain-specific knowledge**: a constant that is wrong for the deployment chain (e.g. block time).
4. **Two adversarial actors**: sandwich/griefing sequences need a multi-actor model.

Always say this in the final report, so "no failing invariant" is not read as "secure".
