# 015: Claude through the Anthropic API writes the answers

**Context.** Answer generation (#12) and generation metrics (#13) need a language model
that reads Arabic and English legal and corporate text, follows citation and abstention
rules, and returns machine-readable replies. Issue #11.

**Options.** A paid API (Claude, OpenAI, ...): strongest Arabic, needs a key, costs per
question. A local model through Ollama: free and offline, slower and weaker in Arabic.
Both behind one interface, chosen in the config.

**Decision (owner).** Claude through the Anthropic Messages API, with the official
`anthropic` SDK in the optional `llm` extra (`make install-llm`). The code talks to a
`Generator` protocol (`src/arag/generate/llm.py`), so another provider can be added later
as one more class; only `provider: anthropic` exists now.

- **Model and settings in the config** (`generation.llm` in `configs/generation.yaml`):
  model id (`claude-opus-5-5`), `max_tokens`, `effort`, timeout and retries. The id is
  exact; the model that actually served each reply is recorded in every answer and in
  `metrics.json` (`served_by`).
- **No temperature.** The current Messages API rejects `temperature`, `top_p` and
  `top_k`, and Claude Opus 5.5 always thinks before answering. `effort` (low to max) is
  the remaining setting; it is fixed per run in the config.
- **Repeatability by caching.** Every reply is cached on disk under
  `data/processed/cache/llm/`, keyed by a hash of the model id and the whole request
  (system prompt, user prompt with passages, output schema, `max_tokens`, `effort`).
  A repeated or resumed run sends no request and gets the same text back. Changing the
  prompt, passages, model or settings changes the key, so nothing stale is reused.
- **Structured replies.** Requests use structured outputs (a JSON schema), so a reply
  is always parseable JSON unless it was cut off or refused.
- **Refusals are results.** A refused or truncated reply is kept with its `stop_reason`
  and counted as a problem. Server-side fallback to another model is **not** enabled:
  it would mix models inside one run.
- **Keys stay out of the repository.** The key is read from the `ANTHROPIC_API_KEY`
  environment variable when the client is created and is never written to configs,
  caches, run folders or logs. `.env` files are git-ignored and blocked by the guard hook.
  Without a key, runs whose replies are all cached still work; the first uncached
  request stops with an explanation. Tests and CI never call the API: they use a fake
  generator and a stand-in SDK module.

**Cost estimate.** Prices: $4 per million input tokens, $20 per million output tokens
(Claude Opus 5.5, December 2026). One answer reads about 4,000 input tokens (five
300-word passages; Arabic takes more tokens per word than English) and writes about
1,000 output tokens including thinking at `effort: medium`: about **$0.04 per answer**.
`configs/generation.yaml` answers every question from two systems' passages, so 100
questions cost about **$8 per uncached run**. LLM-judge metrics (#13) roughly double
that. Repeating a run costs nothing. These are estimates; every run records the real
input and output token counts in `metrics.json` and `summary.md`.

**Consequences.** Answers depend on a hosted model that can change or be retired; the
pinned id, the recorded serving model and the cached replies keep old runs explainable.
A local-model comparison remains possible as another `Generator`.
