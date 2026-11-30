"""M2 SessionPlanner: run the question_planning rules and pick the questions."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from ..core import Fact, InferenceEngine, KnowledgeBase, PlannedQuestion, Session
from .bank import QuestionBank
from .question import Question

SOURCE = "M2"
GROUP = "question_planning"
_LEVELS = {"HIGH": 0, "MEDIUM": 1}


@dataclass
class SessionPlan:
    questions: list[PlannedQuestion]
    engine: InferenceEngine            # its working memory and trace explain the plan

    def why(self, qid: str) -> dict:
        """HOW tree: why this question's competency was targeted."""
        question = next(q for q in self.questions if q.qid == qid)
        return self.engine.trace.how(target_fact(self.engine, question.competency))


class SessionPlanner:
    def __init__(self, kb: KnowledgeBase, bank: QuestionBank | None = None) -> None:
        self.kb = kb
        self.bank = bank or QuestionBank.load()

    def plan(self, session: Session, jd_facts: Iterable[Fact] = (),
             context: Mapping[str, str] | None = None) -> SessionPlan:
        """Fill session.questions. context: {"role": ..., "company": ...} if known."""
        if session.questions:
            raise ValueError("the session already has a plan")
        engine = InferenceEngine(self.kb)
        wm = engine.wm
        wm.assert_all(list(jd_facts))
        wm.assert_all([
            Fact.of("INTERVIEW-FORMAT", session.interview_format, source="M1"),
            Fact.of("SESSION-DURATION", session.duration_min, source="M1"),
            *(Fact.of("COMPETENCY", c, source=SOURCE) for c in self.bank.competencies)])
        engine.forward_chain(GROUP)

        count = wm.facts("QUESTION-COUNT")[0].args[0]
        budget = self.budget_for(engine)
        used: set[str] = set()
        for k in range(1, count + 1):
            picked = self._pick(engine, session.interview_format, used, context or {})
            if picked is None:
                break
            used.add(picked.id)
            qid = f"q{k}"
            session.add_question(PlannedQuestion(qid, picked.render(context), picked.competency,
                                                 budget, reason(engine, picked.competency)))
            wm.assert_all([Fact.of("PLANNED", qid, picked.competency, source=SOURCE),
                           Fact.of("QUESTION", qid, picked.competency, source=SOURCE),
                           Fact.of("BUDGET", qid, budget, source=SOURCE)])
            self._refresh_blocks(engine)
        return SessionPlan(session.questions, engine)

    def budget_for(self, engine: InferenceEngine) -> int:
        """Milliseconds per question, from R3: (D - 5 min) / N."""
        return int(engine.wm.facts("QUESTION-BUDGET")[0].args[0])

    def _refresh_blocks(self, engine: InferenceEngine) -> None:
        """Re-derive BLOCK-COMPETENCY (R4): a block ends once every target is covered."""
        engine.wm.retract(("BLOCK-COMPETENCY", "?_"))
        engine.reset(r.id for r in self.kb.rules_concluding("BLOCK-COMPETENCY"))
        engine.forward_chain(GROUP)

    def _pick(self, engine: InferenceEngine, interview_format: str, used: set[str],
              context: Mapping[str, str]) -> Question | None:
        wm = engine.wm
        blocked = {f.args[0] for f in wm.facts("BLOCK-COMPETENCY")}
        planned = [f.args[1] for f in wm.facts("PLANNED")]
        cues = [f.args[0] for f in wm.facts("JD-CUE")]
        level: dict[str, int] = {}
        for f in wm.facts("TARGET-COMPETENCY"):
            c, rank = f.args[0], _LEVELS[f.args[1]]
            level[c] = min(rank, level.get(c, rank))
        academic = wm.get("PREFER-EXAMPLES", "academic") is not None

        def order(c: str) -> tuple:
            # Least used first, then HIGH, then most mentioned (R23), then the order in
            # which the rules targeted them (R21's defaults before R24's fill-ins).
            targeted = wm.timestamp(target_fact(engine, c))
            return planned.count(c), level[c], -cues.count(c), targeted

        for c in sorted((c for c in level if c not in blocked), key=order):
            options = [q for q in self.bank.find(c, interview_format, used)
                       if q.can_render(context)]
            if options:
                return min(options, key=lambda q: (academic and not q.academic, q.difficulty))
        return None


def target_fact(engine: InferenceEngine, competency: str) -> Fact:
    facts = [f for f in engine.wm.facts("TARGET-COMPETENCY") if f.args[0] == competency]
    return min(facts, key=lambda f: _LEVELS[f.args[1]])


def reason(engine: InferenceEngine, competency: str) -> str:
    """One line for the plan page, e.g. "R2: the job description mentions 'team'"."""
    firing = engine.trace.producer(target_fact(engine, competency))
    cues = [f.args[1] for f in engine.wm.facts("JD-CUE") if f.args[0] == competency]
    if cues:
        listed = ", ".join(f"'{c}'" for c in cues[:3])
        return f"{firing.rule_id}: the job description mentions {listed}"
    text = " ".join(engine.kb.rule(firing.rule_id).description.split())
    return f"{firing.rule_id}: {text}"
