# Experiment log

Newest first. Every entry: date, hypothesis, change, result, conclusion.
Experiments that did not work stay in the log.

## 2026-12-11: First results on the 107-question set (baseline, ablation, lam_alef)

Runs `20261211-193954_baseline`, `20261211-194000_norm-ablation`,
`20261211-194118_lam-alef` (commit dd281d3). recall@5, 95% CIs, 1,000 seeded resamples.

- **Hypothesis.** Dense and hybrid beat BM25; each normalization rule helps BM25 a
  little; repairing the swapped lam-alef helps every method.
- **Change.** First question set (#3). Cross-lingual questions now search only the
  answer's language (decision 020): the first baseline scored 0.000 on all 24 of them
  because the same-language version of the answer always ranked first. A second try
  kept mixed passages in that search; BM25 then ranked a mixed passage first for all
  24, so they were removed. Both earlier runs stay in `results/`.
- **Result.**
  - Overall: BM25 0.461 [0.370, 0.546], dense 0.536 [0.441, 0.625], hybrid 0.577
    [0.485, 0.665], hybrid + rerank 0.748 [0.672, 0.815]. Against BM25: rerank +0.287
    [0.187, 0.381] better, hybrid +0.116 [0.029, 0.207] better, dense +0.075
    [-0.028, 0.175] no difference shown (dense is better at recall@10).
  - BM25 is best on `simple_ar` (0.833) and `numbers_dates` (0.875) and weakest on
    `paraphrase` (0.288) and `mixed_lang` (0.312).
  - Cross-lingual (twin pairs): BM25 0.000 both ways. Dense ar→en 0.625 vs twin 0.736,
    en→ar 0.417 vs 0.667, no gap shown. Hybrid en→ar 0.167 vs 0.667, gap -0.500
    [-0.750, -0.250] worse: fusing a BM25 list that cannot match hurts. Rerank ar→en
    0.917, en→ar 0.667, no gap shown.
  - Ablation (BM25, each rule alone vs none): only tatweel removal is shown to help
    (+0.049 [0.003, 0.103]); all six rules together +0.085 [0.033, 0.138].
    lam_alef alone +0.023 [0.000, 0.058], prefixes +0.012 [-0.034, 0.053]: no
    difference shown.
  - lam_alef on vs off, mean recall@5: BM25 0.461 → 0.480, dense 0.536 → 0.527,
    hybrid 0.577 → 0.599, rerank 0.748 → 0.754. Paired intervals per method still to
    be added to this entry.
- **Conclusion.** Reranking is the only large, clear win. Most single normalization
  rules do nothing measurable on this set. The lam-alef repair moves results by about
  two points at most, far less than the 35% of flagged passages suggests: other words
  in a passage still match. The questions were drafted from passage text, which may
  favour BM25 (dataset card); paraphrase scores are the check on that.

## 2026-12-08: Lam-alef repair and article prefix rules, before/after on real text

- **Hypothesis.** Repairing the swapped lam-alef (research question 4, extraction)
  and stripping the article (الإجازة vs إجازة) let BM25 match words it misses now.
- **Change.** Two switchable rules, both off by default (docs/decisions/013):
  `lam_alef` and `prefixes`. Systems `bm25_only_lam_alef` and `bm25_only_prefixes`
  added to `configs/normalization_ablation.yaml`. Samples below come from a fresh
  `arag download` + `arag ingest -c configs/default.yaml` (597 passages, ingestion
  report unchanged). Passages keep their original text; only a copy is normalized.
- **Result (text only, no retrieval metrics yet).**
  - `lam_alef` makes 2,687 article repairs and 288 لا/إلا repairs in 207 of 363 Arabic
    or mixed passages. Every changed passage carries the `swapped_lam_alef` flag, and
    the clean `labor_regulations_ar` has no change. In flagged passages the query
    words الأجر, الإجازة, الإدارة, لا, إلا appear in 0 passages before and in 28,
    16, 80, 98 and 30 passages after. Distinct Arabic tokens: 18,189 → 17,993.
  - Not repaired, by design: swaps inside a word (خالل 190 times, الئحة 37,
    عمالئنا 5), the proclitic ل swapped at word start (ألغراض for لأغراض), lost
    letters (ثـاث for ثلاث) and the other ligature swaps (اليت for التي).
  - `prefixes` strips 29,924 of 92,077 Arabic tokens; distinct tokens 18,189 →
    15,430. Questions with إجازة now reach 52 passages instead of 46 (إجازة) or 18
    (الإجازة). Collisions seen: التي → تي (437), الذي → ذي (158), الحق → حق (77),
    الله → له (23), والدة → دة (4).

  Before → after, `lam_alef` alone (please check against the PDFs):

  | Passage | Extracted text | With `lam_alef` |
  |---|---|---|
  | `jarir_board_report_2024_ar-0000` | والتجـارة اإللكترونيـة، والجملـة داخـل المملكـة العربيـة السـعودية باإلضاــفة | والتجـارة الإلكترونيـة، والجملـة داخـل المملكـة العربيـة السـعودية بالإضاــفة |
  | `labor_law_amendments_2024_ar-0000` | الثانية يقصد باأللفاظ والعبارات اآلتية | الثانية يقصد بالألفاظ والعبارات الآتية |
  | `pdpl_handbook_ar-0000` | حماية بيانات األفراد وضمان االلتزام باألنظمة | حماية بيانات الأفراد وضمان الالتزام بالأنظمة |
  | `hrsd_worker_rights_guide_ar-0001` | .ال يدخل في حساب فرة التجربة إجازة عيد الفطر و عيد األضحى و اإلجازة | .لا يدخل في حساب فرة التجربة إجازة عيد الفطر و عيد الأضحى و الإجازة |
  | `hr_policy_jtaos_ar-0000` | الدوام و اإلجازات الباب الخامس : الرعاية الطبية واالجتماعية الباب السادس: تقويم األداء | الدوام و الإجازات الباب الخامس : الرعاية الطبية والاجتماعية الباب السادس: تقويم الأداء |
  | `hr_policy_hayat_ar-0000` | اإلصدار الثالث … :الباب األول: االحكام | الإصدار الثالث … :الباب الأول: الاحكام |

  Before → after, `prefixes` alone (and with `lam_alef` on the last row):

  | Passage | Extracted text | With `prefixes` |
  |---|---|---|
  | `labor_regulations_ar-0040` | جدول تحدد فيه المخالفات والعقوبات المقابلة لها التي لا تتجاوز نصــف الحد | جدول تحدد فيه مخالفات عقوبات مقابلة لها تي لا تتجاوز نصــف حد |
  | `pdpl_handbook_ar-0005` | (المصالح المشروعة) كمسوغ نظامي لمعالجة الـبـيـانـات الشخصية، يـجـب إجــــراء تـقـويـم للمصالح المشروعة | (مصالح مشروعة) كمسوغ نظامي لمعالجة بـيـانـات شخصية، يـجـب إجــــراء تـقـويـم مصالح مشروعة |
  | `hrsd_worker_rights_guide_ar-0001` | فـإن تعـدد التجديـد ثـاث مـرات متتاليـة، أو بلغـت مـدة العقـد األصلـي | فـإن تعـدد تجديـد ثـاث مـرات متتاليـة، أو بلغـت مـدة عقـد أصلـي |

- **Conclusion.** Both rules do what they are meant to on real text, and the repair
  touches only flagged passages. Whether they improve retrieval is **not measured
  yet**: the per-rule deltas with paired bootstrap intervals need the human-written
  questions in `data/qrels/questions.jsonl`, which do not exist yet. When they do:
  `uv run arag evaluate -c configs/normalization_ablation.yaml --name ablation`.
  Defaults stay unchanged until then (#5 stays open).

## 2026-12-08 (planned): Cross-lingual gap on twin pairs

- **Hypothesis.** Cross-lingual retrieval (Arabic question → English passage, and
  English question → Arabic passage) finds fewer answers than the same fact asked in
  Arabic about the Arabic passage. BM25 should lose almost everything across
  languages; dense and hybrid with a multilingual model should lose less (research
  question 3, #10).
- **Change.** Questions on the paired Arabic/English documents (Jarir report, labor
  regulations), each `ar_to_en` / `en_to_ar` question linked by a person to a
  `simple_ar` twin (`pair`, decision 014). Every run reports, per system and direction,
  cross-lingual minus twin on the headline metric, with a seeded paired bootstrap 95%
  interval (1,000 resamples).
- **Result.** Not run yet: no numbers until the twin pairs are written by hand in
  `data/qrels/questions.jsonl`. The tooling is in place and tested on fixture questions.
- **Conclusion.** Pending. A gap is claimed only where its interval excludes zero; with
  few pairs, expect wide intervals.

## 2026-12-08: First ingestion of the ten documents

- **Hypothesis.** PyMuPDF extracts the Arabic PDFs well enough to search them.
- **Change.** First run of `arag ingest` with `configs/default.yaml`.
- **Result.** 445 pages, 597 passages. 42 pages are almost empty (covers,
  charts, scanned images). No page is reversed or broken, but **142 pages in 6 of the
  7 Arabic documents have the lam-alef ligature extracted in the wrong order**
  (الأجر → األجر, عملائنا → عمالئنا, لا يتعارض → ال يتعارض). Only
  `labor_regulations_ar` is clean. On flagged pages roughly 4–8% of words are
  affected. Letters joined by other ligatures are sometimes swapped too
  (التي → اليت, مبرم بين → مربم بني); these are not detected yet.
- **Conclusion.** The hypothesis is only partly true. Extraction is a major failure
  cause candidate for research question 4. Flagged, not repaired
  (docs/decisions/001). A repair experiment is a decision for the owner.

## 2026-12-08: Sanity check of the three retrievers on the real corpus

- **Hypothesis.** BM25, dense (multilingual-e5-small) and hybrid return on-topic
  passages for simple questions.
- **Change.** `arag search` with three hand-typed questions (Arabic annual leave,
  English probation period, Arabic Jarir net profit). Not an evaluation: no
  labels, no metrics.
- **Result.** All three return passages from the right document and article area.
  Dense similarity scores are bunched (top three within 0.001 for one query), so
  small score differences decide its ranking.
- **Conclusion.** The pipeline works end to end on real data. Real numbers need the
  hand-written questions in `data/qrels/questions.jsonl`.
