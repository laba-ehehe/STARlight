"""M2 Question, QuestionBank and SessionPlanner."""

from collections import Counter

import pytest

from starlight.core import Fact, Session
from starlight.planner.bank import QuestionBank
from starlight.planner.planner import SessionPlanner
from starlight.planner.question import Question

BANK = QuestionBank.load()


def cue(competency, word):
    return Fact.of("JD-CUE", competency, word, source="M1")


def plan(kb, fmt="phone", minutes=15, facts=(), context=None):
    session = Session(None, fmt, minutes)
    return session, SessionPlanner(kb, BANK).plan(session, facts, context)


# ---------------------------------------------------------------- questions and bank


def test_render_fills_slots_and_refuses_missing_ones():
    q = Question("x", "teamwork", "As a {role} at {company}, what did you do?", ("phone",))
    assert q.slots == {"role", "company"}
    assert q.render({"role": "tester", "company": "Acme"}) == \
        "As a tester at Acme, what did you do?"
    with pytest.raises(KeyError, match="company"):
        q.render({"role": "tester"})


def test_bank_find_filters_by_format_and_used_ids():
    found = BANK.find("teamwork", "phone", exclude={"tw1"})
    assert found and all("phone" in q.formats and q.competency == "teamwork" for q in found)
    assert "tw1" not in {q.id for q in found}


# ---------------------------------------------------------------- planning


def test_15_minute_phone_screen_has_one_question(kb):
    session, p = plan(kb, facts=[cue("leadership", "lead")])
    assert [q.competency for q in p.questions] == ["leadership"]
    assert p.questions[0].budget_ms == 600_000
    assert p.questions[0].reason == "R1: the job description mentions 'lead'"
    assert session.questions is p.questions


def test_45_minute_panel_covers_every_competency_before_repeating(kb):
    _, p = plan(kb, "panel", 45, [cue("teamwork", "team"), cue("conflict", "negotiate")])
    competencies = [q.competency for q in p.questions]
    assert len(competencies) == 6
    assert set(competencies[:2]) == {"teamwork", "conflict"}        # HIGH first
    assert len(set(competencies[:5])) == 5                          # R4
    assert competencies[5] in {"teamwork", "conflict"}              # then a HIGH one again
    assert len({q.text for q in p.questions}) == 6


def test_most_mentioned_competency_wins_when_there_is_one_slot(kb):
    facts = [cue("teamwork", "team"), cue("problem-solving", "debug"),
             cue("problem-solving", "analyze")]
    _, p = plan(kb, facts=facts)
    assert [q.competency for q in p.questions] == ["problem-solving"]
    assert any(f.rule_id == "R23" for f in p.engine.trace.firings)


def test_vague_job_description_uses_the_default_competencies(kb):
    _, p = plan(kb, minutes=23)
    assert [q.competency for q in p.questions] == ["teamwork", "challenges", "problem-solving"]
    assert all(q.reason.startswith("R21: ") for q in p.questions)


def test_early_career_prefers_academic_questions(kb):
    _, p = plan(kb, "panel", 60, [Fact.of("EARLY-CAREER-CUE", "intern")])
    by_text = {q.text: q for q in BANK}
    assert all(by_text[q.text].academic for q in p.questions)


def test_questions_with_slots_need_the_context(kb):
    for minutes in (15, 30, 60):
        _, p = plan(kb, "panel", minutes)
        assert not any("{" in q.text for q in p.questions)


@pytest.mark.parametrize("fmt", ["phone", "video", "panel"])
@pytest.mark.parametrize("minutes", [15, 30, 45, 60])
def test_every_session_gets_its_full_number_of_questions(kb, fmt, minutes):
    _, p = plan(kb, fmt, minutes, [cue("teamwork", "team")])
    assert len(p.questions) == max(1, (minutes - 5) // 6)
    counts = Counter(q.competency for q in p.questions)
    assert max(counts.values()) - min(counts.get(c, 0) for c in BANK.competencies) <= 1 \
        or len(p.questions) < 5


def test_plan_is_explained_and_matches_the_working_memory(kb):
    _, p = plan(kb, facts=[cue("teamwork", "team")])
    why = p.why("q1")
    assert why["rule"] == "R2" and "because" in why
    assert p.engine.wm.get("QUESTION", "q1", "teamwork")
    assert p.engine.wm.get("BUDGET", "q1", 600_000)


def test_replanning_is_refused(kb):
    session, _ = plan(kb)
    with pytest.raises(ValueError, match="already has a plan"):
        SessionPlanner(kb, BANK).plan(session)
