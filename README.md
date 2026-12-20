# fuzzming-skill

An agent skill that turns [FuzzMing](https://github.com/fuzzming/fuzzming) into a workflow any coding agent can run: write Foundry invariant tests for a Solidity contract, fuzz, read failures and coverage, patch, repeat. The agent acts as the LLM, so no API key or Rust install is needed (the CLI is an optional path).

```
fuzzming/
  SKILL.md                      workflow the agent follows
  references/                   design rules, analysis checklist, limitations, CLI
  scripts/setup_profile.sh      patch foundry.toml (profile.fuzzming / profile.coverage)
  scripts/mutate.py             per-round mutation check (isolated copies, parallel, remembers survivors)
  scripts/run_round.sh          build + forge test + coverage + quick mutation sample, prints a VERDICT
  templates/                    Handler / InvariantTest skeletons
```

## Install
- **Claude Code:** `cp -r fuzzming ~/.claude/skills/` (or `<project>/.claude/skills/`)
- **Other agents (Codex, Cursor, Gemini CLI, ...):** copy the folder where the agent loads skills, or point its instructions file (AGENTS.md etc.) at `fuzzming/SKILL.md`.

Requires Foundry (`forge`), python3 and bash. Then ask: *"fuzz src/Vault.sol with fuzzming"*.
