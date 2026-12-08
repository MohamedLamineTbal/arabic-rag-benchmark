# 009: scoring labels on another chunking

**Context.** Questions are labelled with passage ids from the default chunking
(sentences, 300 words, 50 overlap). Comparing chunkings (#8) needs those labels on
other passage sets, and labels must never be rewritten automatically.

**Options.** Relabel every chunking by hand (costly, labels drift); map by page
(too coarse: a page holds several passages); map by shared text (automatic,
traceable, threshold to choose).

**Decision.** A labelled passage maps to every chunk of the same document sharing at
least `min_overlap` (0.5) of the shorter text's words. Each labelled passage becomes a
group: a group is found when any of its chunks is retrieved. Recall counts groups,
nDCG gives one gain per rank, and a group with no chunk counts as a miss and is listed
in `metrics.json` (`labels.unmapped`). The labelling chunking must be ingested first.

**Consequences.** The questions file is untouched. Smaller chunks can match more easily
(any one piece counts), so differences in recall partly reflect the mapping; the
threshold is in the config and reported with every run.
