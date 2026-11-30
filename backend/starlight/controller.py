"""SessionController: one practice session from job description to report.

The CLI and the API both drive this class. It owns no clock: callers pass times on
the session timeline, so a session can also be replayed from files.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .core import AnswerTurn, AudioClip, Fact, KnowledgeBase, Session, Transcript, WorkingMemory
from .feedback.report import SessionReport
from .inference.followup import FollowUpDecision, FollowUpSelector
from .jd.analyzer import JobDescriptionAnalyzer
from .lexicon import KNOWLEDGE_DIR
from .pipeline import analyze_session, answer_facts
from .planner.bank import QuestionBank
from .planner.planner import SessionPlan, SessionPlanner

SPACY_MODEL = "en_core_web_md"


@dataclass(frozen=True)
class Prompt:
    """What the interviewer says next, and which turn answers it."""

    turn_id: str
    qid: str
    text: str
    followup: bool

    def to_dict(self) -> dict:
        return asdict(self)


class SessionController:
    def __init__(self, kb: KnowledgeBase, nlp: Any, bank: QuestionBank | None = None) -> None:
        self.kb = kb
        self.nlp = nlp
        self.jd = JobDescriptionAnalyzer(nlp)
        self.planner = SessionPlanner(kb, bank)
        self.selector = FollowUpSelector(kb)

    @classmethod
    def load(cls) -> SessionController:
        """With the project's knowledge base and spaCy model. Slow; do it once."""
        import spacy

        return cls(KnowledgeBase.load(KNOWLEDGE_DIR), spacy.load(SPACY_MODEL))

    # ---------------------------------------------------------------- setup

    def create_session(self, jd: str | Path, interview_format: str, duration_min: int, *,
                       role: str = "", company: str = "",
                       **session_args: Any) -> tuple[Session, SessionPlan]:
        """jd: pasted text, or a Path to a text or PDF file."""
        doc = self.jd.parse(jd)
        session = Session(doc, interview_format, duration_min, **session_args)
        session.jd_cues = [c.to_dict() for c in self.jd.competency_cues(doc)]
        plan = self.planner.plan(session, self.jd.extract_competencies(doc),
                                 {"role": role, "company": company})
        return session, plan

    # ---------------------------------------------------------------- live

    def finish_turn(self, session: Session, turn: AnswerTurn, *, question_elapsed_ms: int,
                    time_left_ms: int) -> FollowUpDecision:
        """Record an answered turn (with its transcript) and decide what comes next."""
        session.add_answer(turn)
        qid = turn.qid
        followups_asked = len(session.answers_for(qid)) - 1
        facts = [Fact.of("INTERVIEW-FORMAT", session.interview_format, source="M1"),
                 Fact.of("ELAPSED", qid, int(question_elapsed_ms), source="M8"),
                 Fact.of("FOLLOWUPS-ASKED", qid, followups_asked, source="M8"),
                 *answer_facts(session, qid, self.nlp)]
        following = self.next_question(session, qid)
        if following is not None:
            facts += [Fact.of("NEXT-QUESTION", following.qid, source="M8"),
                      Fact.of("BUDGET", following.qid, following.budget_ms, source="M2")]
        asked = {d["rule_id"] for d in session.decisions_for(qid) if d["action"] == "followup"}
        decision = self.selector.select(qid, time_left_ms, WorkingMemory(facts),
                                        question=session.question(qid).text, asked=asked)
        session.decisions.append({
            **decision.to_dict(turn.turn_id),
            "state": {"elapsed_ms": int(question_elapsed_ms),
                      "followups_asked": followups_asked}})
        return decision

    @staticmethod
    def current_prompt(session: Session) -> Prompt | None:
        """The prompt waiting for an answer, or None when the session is over."""
        if not session.answers:
            q = session.questions[0]
            return Prompt(f"{q.qid}.0", q.qid, q.text, False)
        last, decision = session.answers[-1], session.decisions[-1]
        if decision["action"] == "followup":
            turn_no = len(session.answers_for(last.qid))
            return Prompt(f"{last.qid}.{turn_no}", last.qid, decision["text"], True)
        if decision["action"] == "next":
            q = SessionController.next_question(session, last.qid)
            return Prompt(f"{q.qid}.0", q.qid, q.text, False)
        return None

    @staticmethod
    def next_question(session: Session, qid: str) -> Any | None:
        ids = [q.qid for q in session.questions]
        k = ids.index(qid) + 1
        return session.questions[k] if k < len(ids) else None

    # ---------------------------------------------------------------- post-session

    def report(self, session: Session,
               transcribe: Callable[[AudioClip], Transcript] | None = None) -> SessionReport:
        """Full analysis. transcribe: re-transcribe each recording with a better model."""
        if transcribe is not None:
            for turn in session.answers:
                if turn.clip is not None:
                    turn.transcript = transcribe(turn.clip)
        return SessionReport(session, analyze_session(session, self.kb, self.nlp), self.nlp)
