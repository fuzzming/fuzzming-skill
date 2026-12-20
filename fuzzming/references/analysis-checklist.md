# Round-1 security analysis checklist

Read the whole contract before writing any test. Goal: many *independent root causes*, not many ways to trigger one defect. Group equivalent exploit paths under one finding.

- **State corruption:** unauthorised transitions, missing access control.
- **Arithmetic:** overflow/underflow, rounding and truncation, precision loss.
- **Asset accounting:** balance tracking, share/asset ratio drift, ghost divergence.
- **Access control:** privileged functions reachable by anyone.
- **Business logic:** properties that must hold across all valid transitions.
- **Reset/clear completeness:** for every `reset*`, `clear*`, `delete*`, `disable*`, list ALL fields of the affected struct/mapping. For each field not modified, decide whether the omission is intended or a bug.
- **tx.origin:** list every path reading it; flag for the ghost + `vm.prank(a, a)` pattern.
- **External dependencies:** list every call made to them (mocks must implement exactly these).

Output before coding: findings list, what state the handler must track, one line per invariant (the property in math form), and the tx.origin paths if any.
