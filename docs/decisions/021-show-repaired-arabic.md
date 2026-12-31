# 021: show repaired Arabic on screen; keep lam_alef off in evaluation

**Context.** 207 of 597 passages carry the PDF lam-alef swap (اإلجازة for الإجازة), and
the app showed that text as is. Measured on the 107 questions (run
`20261211-194118_lam-alef`), turning `lam_alef` on changes mean recall@5 by -0.9 to +2.2
points per method; the ablation shows no difference for it alone (+0.023 [0.000, 0.058]).

**Options.** Repair at ingestion (hides the defect from the benchmark); turn `lam_alef`
on in the default config (changes the baseline for a gain not shown); repair only what
the screen shows (chosen).

**Decision.** The API returns `display_text` next to `text` for search hits, stored
passages and pages: the extracted text with `repair_lam_alef` applied when the passage
or page is flagged `swapped_lam_alef`, else unchanged (`arag.normalize.display`). The
web shows `display_text` and keeps the extracted text behind "show the extracted text".
`lam_alef` stays off in every evaluation config, so the baseline stays "off-the-shelf".

**Consequences.** Readers see correct Arabic; retrieval, scores and failure reports are
unchanged and still show what the extractor produced. Swaps inside a word (خالل) are
not repaired on screen either, as in decision 013.

**Limit found later (2026-12-31).** The repaired text is not always correct. Where
extraction split a word after its article, the screen shows لا instead of ال (لا تعيين
for التعيين): 18 of the 288 words changed to لا or إلا in the default passages, all in
`hr_policy_hayat_ar` and `hr_policy_jtaos_ar` (details in decision 013). Readers can
check with "show the extracted text"; retrieval and default scores are not affected.
