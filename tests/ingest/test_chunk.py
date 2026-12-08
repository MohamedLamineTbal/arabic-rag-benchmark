from arag.ingest.chunk import (
    Sentence,
    chunk_articles,
    chunk_sentences,
    split_at_articles,
    split_sentences,
)


def _s(words: int, page: int = 1, tag: str = "w") -> Sentence:
    return Sentence(" ".join(f"{tag}{i}" for i in range(words)), page, words)


def test_split_on_punctuation_and_blank_lines() -> None:
    text = "One two. Three\nfour? five\nsix\n\nSeven؟ ثمانية"
    assert [s.text for s in split_sentences(text, 1, 100)] == [
        "One two.",
        "Three four?",  # a single line break inside a sentence becomes a space
        "five six",
        "Seven؟",
        "ثمانية",
    ]


def test_split_on_full_stop_moved_to_line_start() -> None:
    text = "يحق للعامل إجازة\n.تزاد الإجازة"
    assert [s.text for s in split_sentences(text, 1, 100)] == ["يحق للعامل إجازة", ".تزاد الإجازة"]


def test_long_sentences_are_cut() -> None:
    sentences = split_sentences(" ".join(["w"] * 25), 3, max_words=10)
    assert [s.words for s in sentences] == [10, 10, 5]
    assert {s.page for s in sentences} == {3}


def test_chunks_respect_target_and_overlap() -> None:
    sentences = [_s(4, tag=t) for t in "abcdef"]
    chunks = chunk_sentences(sentences, target_words=12, overlap_words=4)
    # a chunk repeats the last sentence of the previous one (4 words fit the overlap)
    assert [c.text.split()[0] for c in chunks] == ["a0", "c0", "e0"]
    assert [len(c.text.split()) for c in chunks] == [12, 12, 8]


def test_no_overlap() -> None:
    chunks = chunk_sentences([_s(5, tag=t) for t in "abc"], target_words=10, overlap_words=0)
    assert [c.text.split()[0] for c in chunks] == ["a0", "c0"]


def test_chunk_pages_span() -> None:
    chunks = chunk_sentences([_s(3, page=1), _s(3, page=2)], target_words=10, overlap_words=0)
    assert (chunks[0].page_start, chunks[0].page_end) == (1, 2)


def test_every_sentence_is_in_some_chunk() -> None:
    sentences = [_s(n, tag=f"s{n}_") for n in (3, 12, 1, 7, 9, 2)]
    chunks = chunk_sentences(sentences, target_words=10, overlap_words=3)
    text = " ".join(c.text for c in chunks)
    assert all(s.text in text for s in sentences)


def test_empty_input() -> None:
    assert chunk_sentences([], 10, 2) == []


def _sentences(*texts: str) -> list[Sentence]:
    return [Sentence(t, 1, len(t.split())) for t in texts]


def test_split_at_articles_cuts_where_an_article_starts() -> None:
    groups = split_at_articles(
        _sentences(
            "مقدمة النظام.",
            "المادة 1 يحق للعامل إجازة. المادة الثانية يجب دفع الأجر.",
            "Article (3) Data is protected.",
            "وفقا للمادة الأولى لا تبدأ مادة جديدة هنا.",
        )
    )
    texts = [" ".join(s.text for s in g) for g in groups]
    assert texts == [
        "مقدمة النظام.",
        "المادة 1 يحق للعامل إجازة.",
        "المادة الثانية يجب دفع الأجر.",
        "Article (3) Data is protected. وفقا للمادة الأولى لا تبدأ مادة جديدة هنا.",
    ]


def test_document_without_articles_is_one_group() -> None:
    sentences = _sentences("one two.", "three four.")
    assert split_at_articles(sentences) == [sentences]


def test_chunk_articles_never_spans_two_articles() -> None:
    sentences = _sentences("المادة 1 a b c.", "d e f.", "المادة 2 g h.")
    chunks = chunk_articles(sentences, target_words=50, overlap_words=0)
    assert [c.text for c in chunks] == ["المادة 1 a b c. d e f.", "المادة 2 g h."]


def test_article_references_do_not_start_an_article() -> None:
    groups = split_at_articles(
        _sentences(
            "Article (3) Subject to",
            "Article (12) of this Law, the worker may resign.",
            "المادة (5) من هذا النظام تطبق هنا.",
            "Article (4) herein applies.",
        )
    )
    assert len(groups) == 1


def test_short_articles_join_the_next_one() -> None:
    sentences = _sentences(
        "Article (1) ........",
        "Article (2) ........",
        "Article (1) Workers have rights under this law.",
        "Article (2) Employers pay wages on time every month.",
    )
    texts = [" ".join(s.text for s in g) for g in split_at_articles(sentences, min_words=7)]
    assert texts == [
        "Article (1) ........ Article (2) ........ Article (1) Workers have rights under this law.",
        "Article (2) Employers pay wages on time every month.",
    ]


def test_short_last_article_joins_the_previous_one() -> None:
    sentences = _sentences("Article (1) one two three four five.", "Article (2) end.")
    groups = split_at_articles(sentences, min_words=5)
    assert [" ".join(s.text for s in g) for g in groups] == [
        "Article (1) one two three four five. Article (2) end."
    ]
