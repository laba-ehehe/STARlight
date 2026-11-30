"""M2 Question: one entry of the question bank."""

from __future__ import annotations

import string
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Question:
    id: str
    competency: str
    text: str
    formats: tuple[str, ...]
    difficulty: int = 1
    academic: bool = False

    @property
    def slots(self) -> set[str]:
        """Names the text needs, e.g. {"role", "company"}."""
        return {name for _, name, _, _ in string.Formatter().parse(self.text) if name}

    def can_render(self, context: Mapping[str, str]) -> bool:
        return all(context.get(slot) for slot in self.slots)

    def render(self, context: Mapping[str, str] | None = None) -> str:
        context = context or {}
        if not self.can_render(context):
            missing = sorted(s for s in self.slots if not context.get(s))
            raise KeyError(f"question {self.id} needs {missing}")
        return self.text.format_map(context)
