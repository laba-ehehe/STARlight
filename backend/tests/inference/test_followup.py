"""M6 FollowUpSelector: session limits first, then the highest-priority gap."""

import json

import jsonschema
import pytest
from helpers import BACKEND, FIXTURES, answer_facts

from starlight.content.facts import content_facts
from starlight.core import Fact, Transcript, WorkingMemory
from starlight.inference.followup import FollowUpSelector
from starlight.speech.facts import speech_facts

Q = "Tell me about a time you worked on a team under a tight deadline."


def state(fmt="panel", elapsed=60_000, asked=0, budget=600_000, has_next=True):
    facts = [Fact.of("INTERVIEW-FORMAT", fmt), Fact.of("QUESTION", "q1", "teamwork"),
             Fact.of("BUDGET", "q1", budget), Fact.of("ELAPSED", "q1", elapsed),
             Fact.of("FOLLOWUPS-ASKED", "q1", asked)]
    if has_next:
        facts += [Fact.of("NEXT-QUESTION", "q2"), Fact.of("BUDGET", "q2", budget)]
    return facts


def select(kb, facts, time_left=1_800_000, **kw):
    return FollowUpSelector(kb).select("q1", time_left, WorkingMemory(facts), question=Q, **kw)


@pytest.mark.parametrize(("name", "rule", "text"), [
    ("strong", None, None),
    ("no_result", "R7", "What was the outcome?"),
    ("we_heavy", "R6", "What did you personally do?"),
    ("hypothetical", "R9", "Can you tell me about a specific time that actually happened?"),
    ("off_topic", "R10", f"Let me ask that again: {Q}"),
])
def test_fixture_decisions(kb, nlp, name, rule, text):
    t = Transcript.load(FIXTURES / "transcripts" / f"{name}.json")
    facts = [*state(), *speech_facts("q1", t, nlp=nlp),
             *content_facts("q1", t, nlp, question=Q, competency="teamwork")]
    d = select(kb, facts)
    assert (d.action, d.rule_id, d.text) == ("followup" if rule else "next", rule, text)
    assert d.decision_ms < 200


def test_gap_is_explained(kb):
    d = select(kb, [*state(), *answer_facts(result=False)])
    assert d.reason == "gap" and d.failed_subgoal == "(RESULT-STATED q1)"
    assert d.how["rule"] == "R7" and d.steps


@pytest.mark.parametrize(("kw", "reason", "rule"), [
    ({"elapsed": 700_000}, "over-budget", "R15"),
    ({"fmt": "phone", "asked": 1}, "cap-reached", "R28"),
    ({"fmt": "video"}, "cap-reached", "R28"),
])
def test_session_limits_skip_the_follow_up(kb, kw, reason, rule):
    d = select(kb, [*state(**kw), *answer_facts(result=False)])
    assert (d.action, d.reason, d.rule_id, d.text) == ("next", reason, rule, None)
    assert d.how["rule"] == rule


def test_no_time_for_the_next_question_ends_the_session(kb):
    d = select(kb, [*state(), *answer_facts(result=False)], time_left=100_000)
    assert (d.action, d.reason, d.rule_id) == ("end", "no-time", "R29")


def test_last_question_ends_the_session(kb):
    d = select(kb, [*state(has_next=False), *answer_facts()])
    assert (d.action, d.reason) == ("end", "complete")


def test_panel_allows_a_second_follow_up_but_never_the_same_one(kb):
    facts = [*state(asked=1), *answer_facts(result=False)]
    assert select(kb, facts).rule_id == "R7"
    d = select(kb, facts, asked={"R7"})
    assert (d.action, d.reason, d.text) == ("next", "already-asked", None)


def test_decision_matches_the_schema(kb):
    schema = json.loads((BACKEND / "schema/session-description.schema.json").read_text())
    ref = {"$schema": schema["$schema"], "$defs": schema["$defs"],
           "$ref": "#/$defs/FollowUpDecision"}
    for d in (select(kb, [*state(), *answer_facts(result=False)]),
              select(kb, [*state(), *answer_facts()])):
        jsonschema.validate(d.to_dict("q1.0"), ref)
