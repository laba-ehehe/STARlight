"""M7 FeedbackGenerator and SessionReport, from transcripts to JSON and XML."""

import json
import xml.etree.ElementTree as ET

import jsonschema
import pytest
from helpers import FIXTURES, spoken

from starlight.core import AnswerTurn, PlannedQuestion, Session, Transcript
from starlight.feedback.generator import FeedbackGenerator
from starlight.feedback.item import CRITERIA
from starlight.feedback.report import SessionReport, schema
from starlight.pipeline import analyze_session

Q = "Tell me about a time you worked on a team under a tight deadline."
NAMES = ("strong", "no_result", "we_heavy", "hypothetical", "off_topic")


def fixture(name):
    return Transcript.load(FIXTURES / "transcripts" / f"{name}.json")


def make(*answers, fmt="phone", decisions=()):
    """A session with one question per answer; an answer is a transcript or a list of turns."""
    s = Session(None, fmt, 30)
    for k, turns in enumerate(answers, 1):
        qid = f"q{k}"
        s.add_question(PlannedQuestion(qid, Q, "teamwork", 600_000, "R2: test"))
        for i, t in enumerate(turns if isinstance(turns, list) else [turns]):
            s.add_answer(AnswerTurn(f"{qid}.{i}", qid, Q, transcript=t))
    s.decisions.extend(decisions)
    return s


@pytest.fixture
def report(kb, nlp):
    def build(session):
        return SessionReport(session, analyze_session(session, kb, nlp), nlp)
    return build


@pytest.fixture
def question(report):
    return lambda turns, **kw: report(make(turns, **kw)).to_json()["session"]["questions"][0]


# ---------------------------------------------------------------- ratings


@pytest.mark.parametrize(("name", "expected"), [
    ("strong", ["strong"] * 4),
    ("no_result", ["strong", "strong", "needs-work", "adequate"]),
    ("we_heavy", ["strong", "strong", "adequate", "adequate"]),
    ("hypothetical", ["strong", "strong", "needs-work", "needs-work"]),
    ("off_topic", ["needs-work", "strong", "needs-work", "needs-work"]),
])
def test_fixture_ratings(question, name, expected):
    assert question(fixture(name))["ratings"] == dict(zip(CRITERIA, expected, strict=True))


def test_never_two_levels_for_one_criterion(kb, nlp):
    turns = [*map(fixture, NAMES), spoken("It went fine I guess."), Transcript([]),
             spoken("I always help people. I'm a team player and I tend to work hard.")]
    engine = analyze_session(make(*turns), kb, nlp)
    rated = [f.args[:2] for f in engine.wm.facts("RATING")]
    assert len(rated) == len(set(rated))


def test_silence_gets_no_strong_rating(question):
    q = question(Transcript([]))
    assert "strong" not in q["ratings"].values()
    assert q["feedback"][0]["rule_id"] == "R30"


# ---------------------------------------------------------------- items


def test_no_result_explains_why_organization_is_not_strong(question):
    q = question(fixture("no_result"))
    item = next(f for f in q["feedback"] if f["rule_id"] == "R7")
    assert item["tip"] and item["how"]["rule"] == "R7"
    [reason] = item["why_not"]["reasons"]
    assert {h["rule"] for h in reason["all_blocking_how"]} == {"R7", "R12", "R40"}
    assert q["rating_explanations"]["organization"]["why_not"]["holds"] is False
    assert q["rating_explanations"]["relevance"]["why_not"] is None


def test_strength_first_and_at_most_three_improvements(question):
    for name in NAMES:
        feedback = question(fixture(name))["feedback"]
        polarity = [f["polarity"] for f in feedback]
        assert polarity == sorted(polarity, key=["positive", "negative", "note"].index)
        assert polarity.count("positive") <= 1 and polarity.count("negative") <= 3
    assert question(fixture("strong"))["feedback"][0]["polarity"] == "positive"


def test_each_filler_is_a_marker_of_one_item(question):
    text = ("Last spring I was on a team. Um, I, uh, wrote the, um, parser for it. "
            "In the end, um, we won and, uh, saved 20 hours.")
    [item] = [f for f in question(spoken(text))["feedback"] if f["rule_id"] == "R14b"]
    assert len(item["markers"]) == 5 and item["span"] == item["markers"][0]["span"]


def test_item_points_at_the_turn_it_happened_in(question):
    follow = spoken("In the end it worked.", offset_ms=90_000)
    q = question([fixture("no_result"), follow])
    item = next(f for f in q["feedback"] if f["rule_id"] == "R8")     # result, no evidence
    assert item["turn"] == "q1.1" and item["span"]["start_ms"] == 90_000
    assert not any(f["rule_id"] == "R7" for f in q["feedback"])


def test_unanswered_question_has_no_ratings(report):
    s = make(fixture("strong"))
    s.add_question(PlannedQuestion("q2", Q, "teamwork", 600_000))
    q2 = report(s).to_json()["session"]["questions"][1]
    assert "ratings" not in q2 and q2["answers"] == []


def test_over_budget_note_comes_from_the_live_state(question):
    decision = {"after_turn": "q1.0", "action": "next", "text": None, "rule_id": "R15",
                "failed_subgoal": None, "decision_ms": 1.0,
                "state": {"elapsed_ms": 700_000, "followups_asked": 0}}
    q = question(fixture("no_result"), decisions=[decision])
    assert [f["rule_id"] for f in q["feedback"] if f["criterion"] == "pacing"] == ["R15"]
    assert "state" not in q["followup_decisions"][0]
    assert not any(f["criterion"] == "pacing" for f in question(fixture("no_result"))["feedback"])


# ---------------------------------------------------------------- session level


def test_repeated_issue_becomes_one_session_pattern(report):
    s = make(fixture("no_result"), fixture("off_topic"))
    patterns = report(s).to_json()["session"]["patterns"]
    assert [p["text"].split(":")[0] for p in patterns].count("Missing result (2 answers)") == 1
    assert {p["rule_id"] for p in patterns} == {"R53"}


def test_video_format_note(report):
    patterns = report(make(fixture("strong"), fmt="video")).to_json()["session"]["patterns"]
    assert [p["rule_id"] for p in patterns] == ["R27"]


# ---------------------------------------------------------------- exports


def test_json_validates_and_segments_belong_to_their_turn(report):
    follow = spoken("In the end, we won second place out of forty teams.", offset_ms=90_000)
    d = report(make([fixture("no_result"), follow], fixture("strong"))).to_json()
    jsonschema.validate(d, schema())
    first, second = d["session"]["questions"][0]["answers"]
    assert [s["label"] for s in second["segments"]] == ["result"]
    assert "result" not in [s["label"] for s in first["segments"]]
    assert "relevance" in first["descriptors"] and "relevance" not in second["descriptors"]


def test_xml_has_the_same_tree(report):
    r = report(make(fixture("no_result"), fixture("strong")))
    root = ET.fromstring(r.to_xml())
    d = r.to_json()["session"]
    assert root.tag == "SessionDescription" and root.find("Session").get("id") == d["id"]
    words = [w["w"] for q in d["questions"] for a in q["answers"]
             for w in a["transcript"]["words"]]
    assert [w.text for w in root.iter("Word")] == words
    n_items = sum(len(q["feedback"]) for q in d["questions"])
    assert len(list(root.iter("FeedbackItem"))) == n_items


def test_xml_survives_special_characters(report):
    t = spoken("I said A & B < C \x0b today.")
    assert ET.fromstring(report(make(t)).to_xml()) is not None


def test_report_is_plain_json(report):
    d = report(make(fixture("we_heavy"))).to_json()
    assert json.loads(json.dumps(d)) == d


def test_generator_rate_unknown_question(kb, nlp):
    s = make(fixture("strong"))
    g = FeedbackGenerator(analyze_session(s, kb, nlp), s)
    assert g.rate("q9", "clarity") is None and g.build("q9") == []
