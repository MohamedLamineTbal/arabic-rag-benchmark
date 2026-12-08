from arag.ingest.chunk import Sentence, chunk_sentences, split_sentences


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
