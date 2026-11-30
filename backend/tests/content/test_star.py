"""M5 StarSegmenter on the transcript fixtures and on single sentences."""

from itertools import pairwise

import pytest
from helpers import FIXTURES, spoken

from starlight.content.star import StarSegmenter, action_verbs
from starlight.core import Transcript

S, T, A, R = "situation", "task", "action", "result"

EXPECTED = {
    "strong": [S, S, T, A, A, A, A, A, A, A, R, R],
    "no_result": [S, S, A, A, None],
    "we_heavy": [S, A, A, A, R],
    "hypothetical": [A, A, A, A, A],
}


def fixture(name):
    return Transcript.load(FIXTURES / "transcripts" / f"{name}.json")


@pytest.mark.parametrize("name", EXPECTED)
def test_fixture_labels(nlp, name):
    labels = StarSegmenter(fixture(name), nlp).label_sentences()
    assert [x.label for x in labels] == EXPECTED[name], [x.evidence for x in labels]


def test_off_topic_has_no_situation_task_or_result(nlp):
    assert {s.label for s in StarSegmenter(fixture("off_topic"), nlp).segments()} <= {A}


def test_consecutive_labels_merge_into_segments(nlp):
    t = fixture("strong")
    segs = StarSegmenter(t, nlp).segments()
    assert [(s.label, s.index, len(s.sentences)) for s in segs] == [
        (S, 0, 2), (T, 1, 1), (A, 2, 7), (R, 3, 2)]
    sentences = t.sentences()
    assert segs[2].span.start_ms == sentences[3].span.start_ms
    assert segs[2].span.end_ms == sentences[9].span.end_ms
    assert all(a.span.end_ms <= b.span.start_ms for a, b in pairwise(segs))


def test_unlabeled_sentences_split_nothing_into_segments(nlp):
    assert [s.label for s in StarSegmenter(fixture("no_result"), nlp).segments()] == [S, A]


def test_follow_up_turn_supplies_the_result(nlp):
    """Answering "What was the result?" adds a Result segment in the second turn."""
    follow = spoken("In the end, we won second place out of forty teams.", offset_ms=90_000)
    segs = StarSegmenter([fixture("no_result"), follow], nlp).segments()
    assert segs[-1].label == R and segs[-1].span.start_ms == follow.span.start_ms


def test_segments_never_cross_turns(nlp):
    turns = [spoken("I wrote the parser."), spoken("I tested the parser.", offset_ms=60_000)]
    assert [s.label for s in StarSegmenter(turns, nlp).segments()] == [A, A]


def test_evidence_explains_the_label(nlp):
    [x] = StarSegmenter(spoken("As a result, sales went up 20 percent."), nlp).label_sentences()
    assert x.label == R and "result: cue 'as a result'" in x.evidence
    assert "result: number '20 percent'" in x.evidence


def test_result_number_needs_a_number(nlp):
    [x] = StarSegmenter(spoken("There were many late nights."), nlp).label_sentences()
    assert x.scores[R] == 0


def test_empty_answer(nlp):
    seg = StarSegmenter(Transcript([]), nlp)
    assert seg.label_sentences() == [] and seg.segments() == []


@pytest.mark.parametrize(("text", "verbs"), [
    ("I wrote the tests and fixed the build.", [("wrote", False), ("fixed", False)]),
    ("My teammate and I designed the API.", [("designed", False)]),
    ("I would call the client and explain the delay.", [("call", True), ("explain", True)]),
    ("They rewrote the API.", []),
    ("I had a good team.", []),
])
def test_first_person_action_verbs(nlp, text, verbs):
    assert [(v.text, cond) for _, v, cond in action_verbs(nlp(text))] == verbs
