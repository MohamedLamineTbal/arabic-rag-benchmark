# 002: About 300-word passages cut at sentence ends

**Context.** Relevance labels point to passages, so chunking must be settled early.

**Options.** Fixed word windows; sentence-aware packing; one passage per page.

**Decision.** Pack whole sentences up to about 300 words, with up to 50 words of
whole-sentence overlap. Sentences over 400 words are cut. Headers and footers are
only searched for in the first and last 3 lines of a page.

**Consequences.** Passages are short enough for a precise label and long enough
to hold an article. Changing these settings changes passage ids and invalidates
labels; the validator reports this.
