# 022: open models on Groq as the answer and judge model

**Context.** Answers and the LLM judge only supported Claude (decision 015). The owner
has a free Groq key. Groq serves open models, among them `openai/gpt-oss-120b`,
`qwen/qwen3.8-27b` and the Arabic `allam-2-7b` (4,096-token context, too short for five
passages).

**Options.** Replace Anthropic with Groq; add Groq as a second provider chosen in the
config (chosen); route both through a third-party gateway (one more service and key).

**Decision.** `LLMConfig.provider` is `anthropic` or `groq`. `GroqGenerator` calls
Groq's OpenAI-compatible Chat Completions API at `https://api.groq.com/openai/v1`
through the `openai` SDK (in the `llm` extra), with the key from `GROQ_API_KEY`.
Replies are requested as JSON with the same schema (`response_format` `json_schema`,
strict) and cached on disk like Claude's. `effort` stays in the request and its cache
key but is not sent, since not every model on Groq accepts a reasoning effort.
`configs/generation.yaml` uses `openai/gpt-oss-120b` for answers and the judge.

**Consequences.** Switching provider or model is a config change, and cached replies of
one model are never served for another. The judge and the answer model are now the
same open model; judge agreement must be measured again.
