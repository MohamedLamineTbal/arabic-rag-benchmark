# 007: grow the benchmark into a research platform

**Context.** The benchmark only measures retrieval, from the command line and a local
Gradio app. The goal is a platform to evaluate and improve Arabic RAG, plus a working
system built from the best configurations.

**Options.** Keep a CLI benchmark; build a chatbot with some metrics; build a research
platform around the existing evaluation engine.

**Decision.** A research platform: the Python package stays the engine, FastAPI exposes
it, and a Next.js app adds the Experiment Lab, Datasets, Playground and Reports. Build
order: evaluation, RAG engine, backend, web, scale, report (docs/roadmap.md).

**Consequences.** Evaluation rules do not change: human-written questions and labels,
bootstrap intervals, never-overwritten runs. LLM-judged metrics must report agreement
with human labels. The Gradio app stays until the web platform replaces it.
