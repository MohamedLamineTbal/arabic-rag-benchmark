# 006: a local Gradio interface, kept apart from the core

**Context.** Testing searches and writing questions by hand from the command line is slow.

**Options.** No interface; a web app (FastAPI + frontend); a Gradio app.

**Decision.** A Gradio app run locally with `arag app`. Gradio is an optional `app`
extra. All behaviour lives in `arag.app.logic`, which is tested without Gradio; the
question tab only saves what the person typed and ticked, and runs the same validator.
The main page shows end users only documents, pages and text; scores, passage ids,
methods and extraction warnings stay in an Admin tab.

**Consequences.** CI stays fast. The app is for local use, not deployment; a
public site would be a separate step.
