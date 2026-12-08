# 012: failure causes, suggested automatically and confirmed by a person

**Context.** Research question 4 asks which failure causes dominate. Causes are
judgments, like relevance labels, so they cannot be decided by code alone.

**Options.** Rule-based causes only (fast, unverified); a person labels everything
from scratch (slow); rules suggest, a person confirms (chosen).

**Decision.** A failure is an answerable question with no labelled passage in the top
`evaluation.failures.k` (10). Hints, in order: extraction flags on the expected passage,
chunking (label not in this chunking, or answer over several passages), normalization
(more shared words with all rules on), numbers missing from the passage, semantics
(different languages, or few shared words). The first hint is the suggestion. Confirmed
causes live in `data/qrels/failure_causes.jsonl`, written by a person only.

**Consequences.** Findings report confirmed causes; suggestions are shown apart and never
counted as findings. Word overlap counts function words, so hints are rough.
