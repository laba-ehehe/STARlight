"""M7 FeedbackItem: one line of feedback, with its evidence and explanation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core import TimeSpan

CRITERIA = ("relevance", "clarity", "organization", "examples")


@dataclass
class FeedbackItem:
    criterion: str                     # one of CRITERIA, or pacing | session
    polarity: str                      # positive | negative | note
    text: str
    rule_id: str
    tip: str | None = None
    span: TimeSpan | None = None
    turn: str | None = None            # the turn the span lies in
    strength: float = 1.0
    how: dict[str, Any] | None = None
    why_not: dict[str, Any] | None = None   # why the criterion is not rated strong
    markers: list[dict[str, Any]] = field(default_factory=list)   # each filler, pause, ...

    def to_dict(self) -> dict:
        d: dict[str, Any] = {
            "criterion": self.criterion, "polarity": self.polarity, "text": self.text,
            "tip": self.tip, "span": self.span.to_dict() if self.span else None,
            "turn": self.turn, "rule_id": self.rule_id,
            "strength": round(self.strength, 3), "why_not": self.why_not,
        }
        if self.how is not None:
            d["how"] = self.how
        if self.markers:
            d["markers"] = self.markers
        return d
