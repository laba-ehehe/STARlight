"""M2 QuestionBank: the questions in knowledge/questions.yaml."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator
from pathlib import Path

import yaml

from ..lexicon import KNOWLEDGE_DIR
from .question import Question


class QuestionBank:
    def __init__(self, questions: Iterable[Question]) -> None:
        self.questions = list(questions)

    @classmethod
    def load(cls, path: str | Path | None = None) -> QuestionBank:
        path = Path(path) if path else KNOWLEDGE_DIR / "questions.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls(Question(q["id"], q["competency"], q["text"], tuple(q["formats"]),
                            int(q.get("difficulty", 1)), bool(q.get("academic", False)))
                   for q in data["questions"])

    @property
    def competencies(self) -> list[str]:
        return list(dict.fromkeys(q.competency for q in self.questions))

    def find(self, competency: str, interview_format: str,
             exclude: Collection[str] = ()) -> list[Question]:
        """Questions for a competency and format, without the ids already used."""
        return [q for q in self.questions
                if q.competency == competency and interview_format in q.formats
                and q.id not in exclude]

    def __iter__(self) -> Iterator[Question]:
        return iter(self.questions)

    def __len__(self) -> int:
        return len(self.questions)
