"""Glue shared by the CLI and the API: recorded turns → facts → conclusions."""

from __future__ import annotations

from typing import Any

from .content.facts import content_facts
from .core import Fact, InferenceEngine, KnowledgeBase, Session, Transcript
from .speech.facts import speech_facts

ANALYSIS_GROUPS = ("answer_analysis", "delivery")


def transcripts_for(session: Session, qid: str) -> list[Transcript]:
    return [t.transcript for t in session.answers_for(qid) if t.transcript is not None]


def answer_facts(session: Session, qid: str, nlp: Any) -> list[Fact]:
    """M4 and M5 facts of one question, over all of its turns. Empty if unanswered."""
    turns = transcripts_for(session, qid)
    if not turns:
        return []
    q = session.question(qid)
    return [Fact.of("QUESTION", qid, q.competency, source="M2"),
            Fact.of("BUDGET", qid, q.budget_ms, source="M2"),
            *speech_facts(qid, turns, nlp=nlp),
            *content_facts(qid, turns, nlp, question=q.text, competency=q.competency)]


def analyze_session(session: Session, kb: KnowledgeBase, nlp: Any) -> InferenceEngine:
    """Post-session pass: a new working memory, every answer, analysis → rating → feedback."""
    engine = InferenceEngine(kb)
    engine.wm.assert_fact(Fact.of("INTERVIEW-FORMAT", session.interview_format, source="M1"))
    for q in session.questions:
        engine.wm.assert_all(answer_facts(session, q.qid, nlp))
        # Session state as the last live decision of this question saw it, so pacing
        # notes are the ones that really happened.
        for decision in session.decisions:
            if decision["after_turn"].rsplit(".", 1)[0] == q.qid and "state" in decision:
                engine.wm.retract(("ELAPSED", q.qid, "?_"))
                engine.wm.retract(("FOLLOWUPS-ASKED", q.qid, "?_"))
                engine.wm.assert_all([
                    Fact.of("ELAPSED", q.qid, decision["state"]["elapsed_ms"], source="M8"),
                    Fact.of("FOLLOWUPS-ASKED", q.qid, decision["state"]["followups_asked"],
                            source="M8")])
    engine.forward_chain([*ANALYSIS_GROUPS, "session_control"])
    engine.forward_chain("rating")
    engine.forward_chain("feedback")
    return engine
