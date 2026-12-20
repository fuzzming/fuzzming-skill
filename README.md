# fuzzming-skill

An agent skill that lets a coding agent be the LLM behind [FuzzMing](https://github.com/fuzzming/fuzzming). FuzzMing runs its normal loop (analysis, handler and invariant generation, forge, coverage, bug tracking); instead of an API key, each LLM call is handed to the agent through files and answered by a fresh subagent.

```
fuzzming/
  SKILL.md                 how the agent drives FuzzMing and answers requests
  scripts/handoff.py       list / show / answer FuzzMing's pending requests
  references/cli.md        installing the FuzzMing build that has agent mode
  references/limitations.md what invariant fuzzing cannot find
```

## Install
- **Claude Code:** `cp -r fuzzming ~/.claude/skills/` (or `<project>/.claude/skills/`)
- Requires: the `fuzzming` binary with agent mode (see `fuzzming/references/cli.md`), Foundry, python3.

Then ask: *"fuzz src/Vault.sol with fuzzming"*.
