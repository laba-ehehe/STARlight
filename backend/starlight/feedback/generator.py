"""M7 FeedbackGenerator: read the rule conclusions and turn them into feedback.

It decides nothing about the answer itself. Which items exist, how many are shown
(R51) and which strengths may lead (R17) are conclusions of the rules.
"""

from __future__ import annotations

from typing import Any

from ..core import Fact, InferenceEngine, Session, TimeSpan
from .item import CRITERIA, FeedbackItem

# Rules that mark single moments give one item plus a marker per moment.
_MARKER_PRED = "CLARITY-ISSUE"


class FeedbackGenerator:
    """engine: an engine that has run the analysis, rating and feedback groups."""

    def __init__(self, engine: InferenceEngine, session: Session) -> None:
        self.engine = engine
        self.session = session

    # ---------------------------------------------------------------- per answer

    def build(self, qid: str) -> list[FeedbackItem]:
        """One strength (if any), then the improvements (capped), then pacing notes."""
        return [*self._strengths(qid)[:1], *self._improvements(qid), *self._notes(qid)]

    def rate(self, qid: str, criterion: str) -> str | None:
        fact = self._rating(qid, criterion)
        return fact.args[2] if fact else None

    def ratings(self, qid: str) -> dict[str, str]:
        rated = ((c, self.rate(qid, c)) for c in CRITERIA)
        return {c: level for c, level in rated if level}

    def explain_rating(self, qid: str, criterion: str) -> dict[str, Any] | None:
        """HOW the rating was concluded and, unless it is strong, WHY NOT strong."""
        fact = self._rating(qid, criterion)
        if fact is None:
            return None
        firing = self.engine.trace.producer(fact)
        return {"level": fact.args[2], "rule_id": firing.rule_id,
                "how": self.engine.trace.how(fact), "why_not": self._why_not(qid, criterion)}

    def _rating(self, qid: str, criterion: str) -> Fact | None:
        return self.engine.wm.first(("RATING", qid, criterion, "?_"))

    def _why_not(self, qid: str, criterion: str) -> dict[str, Any] | None:
        if self.rate(qid, criterion) in (None, "strong"):
            return None
        return self.engine.trace.why_not(("RATING", qid, criterion, "strong"),
                                         self.engine.kb, self.engine.wm)

    # ---------------------------------------------------------------- items

    def _strengths(self, qid: str) -> list[FeedbackItem]:
        items = []
        for lead in self.engine.wm.facts("LEAD-STRENGTH"):
            if lead.args[0] == qid:
                strength = self.engine.wm.get("STRENGTH", *lead.args)
                items.append(self._item(qid, strength))
        return self._ranked(items)

    def _improvements(self, qid: str) -> list[FeedbackItem]:
        items = self._ranked([self._item(qid, f) for f in self.engine.wm.facts("ISSUE")
                              if f.args[0] == qid])
        cap = self.engine.wm.first(("FEEDBACK-CAP", qid, "?_"))
        return items[:cap.args[1]] if cap else items

    def _notes(self, qid: str) -> list[FeedbackItem]:
        """Pacing notes of rules that fired for this question, e.g. R15."""
        items: dict[str, FeedbackItem] = {}
        for firing in self.engine.trace.firings:
            block = self.engine.kb.rule(firing.rule_id).feedback
            if block and block["polarity"] == "note" and firing.bindings.get("?q") == qid:
                items.setdefault(firing.rule_id, self._item(qid, firing.produced[0]))
        return list(items.values())

    def _item(self, qid: str, fact: Fact) -> FeedbackItem:
        firing = self.engine.trace.producer(fact)
        rule = self.engine.kb.rule(firing.rule_id)
        block = rule.feedback
        negative = block["polarity"] == "negative"
        markers = [f for f in self.engine.wm.facts(_MARKER_PRED)
                   if f.args[0] == qid and f.span
                   and self.engine.trace.producer(f).rule_id == rule.id
                   and isinstance(f.args[2], int)] if negative else []
        span = fact.span if fact.span and not markers else None
        if markers:
            span = min((m.span for m in markers), key=lambda s: s.start_ms)
        return FeedbackItem(
            block["criterion"], block["polarity"], block["text"], rule.id, block.get("tip"),
            span, self._turn_at(qid, span), firing.strength, self.engine.trace.how(fact),
            self._why_not(qid, block["criterion"]) if negative else None,
            [{"text": str(m.args[1]), "span": m.span.to_dict()}
             for m in sorted(markers, key=lambda m: m.span.start_ms)])

    def _ranked(self, items: list[FeedbackItem]) -> list[FeedbackItem]:
        """Rule priority, then how strongly the rule fired, then the rules' order."""
        order = {r.id: i for i, r in enumerate(self.engine.kb.rules)}
        return sorted(items, key=lambda i: (-self.engine.kb.rule(i.rule_id).priority,
                                            -i.strength, order[i.rule_id]))

    def _turn_at(self, qid: str, span: TimeSpan | None) -> str | None:
        turns = self.session.answers_for(qid)
        if span is not None:
            for t in turns:
                if t.span and t.span.start_ms <= span.start_ms <= t.span.end_ms:
                    return t.turn_id
        return turns[0].turn_id if turns else None

    # ---------------------------------------------------------------- whole session

    def patterns(self) -> list[FeedbackItem]:
        """Notes about the whole session: repeated issues (R53) and the format (R27)."""
        items = []
        for fact in self.engine.wm.facts("SESSION-PATTERN"):
            _, kind, n = fact.args
            items.append(self._session_note(
                fact, f"{kind.replace('-', ' ').capitalize()} ({n} answers): "))
        for fact in self.engine.wm.facts("FOLLOWUP-CAP"):
            if self.engine.kb.rule(self.engine.trace.producer(fact).rule_id).feedback:
                items.append(self._session_note(fact))
        return items

    def _session_note(self, fact: Fact, prefix: str = "") -> FeedbackItem:
        firing = self.engine.trace.producer(fact)
        block = self.engine.kb.rule(firing.rule_id).feedback
        return FeedbackItem(block["criterion"], block["polarity"], prefix + block["text"],
                            firing.rule_id, block.get("tip"), strength=firing.strength,
                            how=self.engine.trace.how(fact))
