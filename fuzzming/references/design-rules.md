# Handler / invariant design rules

Breaking these causes compile errors or false positives that waste whole rounds.

## Correctness of the tests
1. **External calls only.** Handlers call the target; never reimplement its logic, import its internal libraries (FullMath, SafeMath), or copy its formulas. If it has `getFee()`, call it and store the result.
2. **No hallucinations.** Only call functions and read variables that exist in the source. Verify each reference.
3. **Ghost state tracks inputs, not outputs.** Ghost variables record what *you sent* (deposits, withdrawals), never the contract's return values. Invariant: `vault.totalAssets() == ghost_deposits - ghost_withdrawals`. Mirroring return values is circular and blind to the bug.
4. **Initialise ghost state** in the constructor to match the deployed state, and when registering an actor read its current balance rather than assuming zero.
5. **Invariants must hold at t=0**, right after setUp, before any handler call.
6. **No tautologies** (`uint >= 0`).
7. **No try/catch around target calls.** Pre-check conditions (`if (bal == 0) return; amount = bound(amount, 1, bal);`). Unexpected reverts must propagate; they signal bugs.
8. **Match `require` bounds exactly.** For each handler, read every `require` in the target function and bound inputs to the same constants. Otherwise you get false positives.
9. **Handler is the caller.** Calls come from `address(this)`. Use `vm.prank(user)` to simulate users, and key ghost mappings by the real caller.
10. **Actors array is the only source of addresses.** Deploy/register every address the target touches in the constructor and push into `actors`; pick with `actors[seed % actors.length]`. Never derive addresses via keccak/uint160. Guard against duplicates with `mapping(address=>bool) ghost_isActor`. `addActor` must be `public`.
11. **Mock external dependencies** with a minimal `contract MockDep {}` placed above the Handler in the same file (no separate file). Mocks need mutable state plus setters, and handlers that fuzz those values, so branches depending on them become reachable.
12. **tx.origin** (if the target reads it anywhere): it cannot be tested from a view invariant, because `tx.origin` is the test contract there. Pattern: ghost variable → handler calls `vm.prank(actor, actor)` (two-arg form sets both `msg.sender` and `tx.origin`), calls the target, stores the result in the ghost → invariant reads only the ghost.
13. **Invariants are `view`** and must not use cheat codes (`vm.prank/warp/roll/deal`). State setup belongs in handlers.
14. **Access handler state via getters** from the InvariantTest (`handler.actorsLength()`, `handler.actors(i)`); define any getter you need. Public arrays do not expose a length getter.

## Solidity pitfalls
15. `setUp` calls only `targetContract(address(handler))`; never `targetSelector(...)` with a string.
16. ASCII only in string literals (no em-dashes, smart quotes).
17. `bound` needs `uint256`; cast first (`bound(uint256(x), ...)`). Cap amounts at `type(uint128).max`, never `type(uint256).max`.
18. Do not redefine Test helpers (`bound`, `makeAddr`, `deal`); no raw bytecode (use `new C()`).
19. No unused locals; no local variable shadowing a function/state variable; no function named like a public state variable (duplicate getter).
20. Constants and getters via the instance (`target.MAX()`), not the type name. Structs defined inside a contract: `Contract.StructName`; count tuple fields exactly when destructuring.
21. `assert(cond)` takes one arg; use `require(cond, "msg")` for a message. No `Math.min/max`; use ternaries.
22. Solidity 0.7.x: ≤4 locals per function (stack too deep), split invariants into one property each, cast to `uint256` before `assertEq/Le/Ge`, add `pragma experimental ABIEncoderV2;`.
23. **Match the target's pragma** exactly; do not change it.
24. Imports: resolve relative imports of the target from the workspace root (`import {Token} from "src/Token.sol";`).
25. **Patch rounds:** every new name assigned in the constructor must also be declared as a state variable in the same edit ("Undeclared identifier" wastes the round).
