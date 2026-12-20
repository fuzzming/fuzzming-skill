# Installing the FuzzMing build with agent mode

Agent mode (`fuzzming run --agent`, no model or API key) is a change to FuzzMing that adds a file-handoff LLM client. Until it is released on crates.io, install from the branch that contains it:

```bash
git clone https://github.com/fuzzming/fuzzming && cd fuzzming
git checkout agent-handoff-llm        # branch with the change (once pushed)
cargo install --path .                # needs Rust stable and Foundry (forge)
fuzzming --version
```

Normal API-key mode still works unchanged: `fuzzming run --model anthropic/claude-3-5-sonnet-20241022 --llm-key $KEY ...`.

Protocol (for reference): FuzzMing writes `.fuzzming/agent_llm/request-NNNN.json` (`system`, `user` prompts) and waits for `response-NNNN.txt` (or `response-NNNN.error`). `scripts/handoff.py` writes responses atomically.
