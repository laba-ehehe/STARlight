"""M6 FollowUpSelector: decide what the interviewer says after an answer."""

from __future__ import annotations

import time
from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Any

from ..core import Fact, InferenceEngine, KnowledgeBase, WorkingMemory

LIVE_GROUPS = ("answer_analysis", "delivery", "session_control")


@dataclass
class FollowUpDecision:
    action: str                        # followup | next | end
    reason: str                        # complete | gap | over-budget | cap-reached |
    #                                    no-time | already-asked | no-follow-up
    text: str | None = None
    rule_id: str | None = None         # the rule that decided: R7, R15, R28, ...
    failed_subgoal: str | None = None
    decision_ms: float = 0.0
    how: dict[str, Any] | None = None  # why the gap (or the skip) was concluded
    steps: list[str] = field(default_factory=list)

    def to_dict(self, after_turn: str) -> dict:
        """FollowUpDecision of the session description schema."""
        return {"after_turn": after_turn, "action": self.action, "text": self.text,
                "rule_id": self.rule_id, "failed_subgoal": self.failed_subgoal,
                "decision_ms": round(self.decision_ms, 2)}


class FollowUpSelector:
    def __init__(self, kb: KnowledgeBase) -> None:
        self.kb = kb
        self.last_engine: InferenceEngine | None = None

    def select(self, qid: str, time_left_ms: int | None, wm: WorkingMemory, *,
               question: str = "", asked: Collection[str] = ()) -> FollowUpDecision:
        """Decide after an answer.

        wm: a fresh working memory with the answer's M4 and M5 facts plus the session
            state (QUESTION, BUDGET, ELAPSED, FOLLOWUPS-ASKED, INTERVIEW-FORMAT and, if
            another question is planned, NEXT-QUESTION).
        question: the question's text, for follow-ups that repeat it (R10).
        asked: rule ids whose follow-up this question already got; never asked twice.
        """
        start = time.perf_counter()
        if time_left_ms is not None:
            wm.assert_fact(Fact.of("TIME-LEFT", int(time_left_ms), source="M8"))
        engine = self.last_engine = InferenceEngine(self.kb, wm)
        engine.forward_chain(LIVE_GROUPS)
        decision = self._decide(engine, qid, question, asked)
        decision.decision_ms = (time.perf_counter() - start) * 1000
        return decision

    def _decide(self, engine: InferenceEngine, qid: str, question: str,
                asked: Collection[str]) -> FollowUpDecision:
        wm = engine.wm
        closing = wm.facts("GO-TO-CLOSING")
        move_on = "next" if wm.facts("NEXT-QUESTION") and not closing else "end"

        def stop(reason: str, fact: Fact | None = None, **extra: Any) -> FollowUpDecision:
            firing = engine.trace.producer(fact) if fact else None
            return FollowUpDecision(move_on, reason, rule_id=firing.rule_id if firing else None,
                                    how=engine.trace.how(fact) if fact else None, **extra)

        if closing:
            return stop("no-time", closing[0])
        for fact in wm.facts("SKIP-FOLLOWUP"):
            if fact.args[0] == qid:
                return stop(fact.args[1], fact)

        result = engine.backward_chain(("COMPLETE", qid))
        if result.proven:
            return stop("complete", steps=result.steps)
        if result.followup is None or result.followup_rule in asked:
            reason = "already-asked" if result.followup else "no-follow-up"
            return stop(reason, result.blocking, failed_subgoal=result.failed_subgoal,
                        steps=result.steps)
        return FollowUpDecision(
            "followup", "gap", result.followup.replace("{question}", question),
            result.followup_rule, result.failed_subgoal,
            how=engine.trace.how(result.blocking) if result.blocking else None,
            steps=result.steps)
