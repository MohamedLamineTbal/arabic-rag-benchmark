# 001: Flag extraction problems instead of repairing them

**Context.** PyMuPDF extracts 6 of the 7 Arabic PDFs with the lam-alef ligature
in the wrong order (الأجر comes out as األجر), on 142 of 445 pages. Some fixtures
also come out with whole words reversed.

**Options.** Repair the text with rules; switch extractors or OCR; or keep the text
and flag the pages.

**Decision.** Keep the extracted text, flag each page (`empty`, `reversed`,
`broken`, `swapped_lam_alef`) and carry the flags onto passages and into
per-query results.

**Consequences.** Retrieval is measured on what a real pipeline would see, and
failures can be attributed to extraction (research question 4). A repair step
(only the unambiguous word-initial case is safe) is a separate experiment the
owner decides on, because it changes what is being evaluated.
