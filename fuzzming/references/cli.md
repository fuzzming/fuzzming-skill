# Optional: the FuzzMing CLI

Autonomous version of the same loop; it calls an LLM itself. Needs Rust, Foundry and an API key.

```bash
cargo install fuzzming
export LLM_MODEL=anthropic/claude-3-5-sonnet-20241022   # prefixes: openrouter/ groq/ openai/ anthropic/
export LLM_KEY=...                                      # never commit this
fuzzming run --targets src/Vault.sol --max-rounds 5 --defaults
fuzzming report        # summary of the last run (.fuzzming/<Contract>/)
fuzzming run --demo    # mock run, no LLM calls
```
Config is saved in `fuzzming.config` (contains the key: add to .gitignore). Source: https://github.com/fuzzming/fuzzming
