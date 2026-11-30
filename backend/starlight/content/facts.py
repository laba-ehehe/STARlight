"""M5 → working memory: content measures as facts (PLAN §4, content facts)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..core import Fact, Transcript
from ..lexicon import Lexicon
from .analyzer import ContentAnalyzer

SOURCE = "M5"


def content_facts(qid: str, turns: Transcript | Sequence[Transcript], nlp: Any = None, *,
                  question: str = "", competency: str = "", lexicon: Lexicon | None = None,
                  analyzer: ContentAnalyzer | None = None) -> list[Fact]:
    """Every M5 fact of one answer. turns: the main answer and its follow-up answers."""
    c = analyzer or ContentAnalyzer(turns, nlp, question=question, competency=competency,
                                    lexicon=lexicon)
    if not c.sentences:
        return []
    facts: list[Fact] = []

    def add(*terms: Any, span: Any = None) -> None:
        facts.append(Fact.of(*terms, span=span, source=SOURCE))

    for seg in c.segments:
        add("STAR-SEGMENT", qid, seg.label, seg.index, span=seg.span)
    has_context, opening = c.context_in_opening()
    add("CONTEXT-IN-OPENING", qid, "yes" if has_context else "no", span=opening)
    if pronouns := c.pronoun_ratio():
        add("PRONOUN-RATIO", qid, round(pronouns[0], 2), span=pronouns[1])
    add("ACTION-SHARE", qid, round(c.share("action"), 2), span=c.label_span("action"))
    add("SITUATION-SHARE", qid, round(c.share("situation"), 2), span=c.label_span("situation"))
    if conditional := c.conditional_share():
        add("CONDITIONAL-SHARE", qid, round(conditional[0], 2), span=conditional[1])
    for number in c.quantified_results():
        add("QUANTIFIED-RESULT", qid, number.text, span=number.span)
    for m in c.reactions():
        add("STAKEHOLDER-REACTION", qid, m.phrase, span=m.span)
    for m in c.negative_outcomes():
        add("NEGATIVE-OUTCOME", qid, m.phrase, span=m.span)
    add("RELEVANCE", qid, round(c.relevance(), 2), span=c.span)
    if reflection := c.reflection():
        add("REFLECTION", qid, span=reflection.span)
    add("STORY-COUNT", qid, c.story_count())
    for pred, matches in [("HEDGE", c.hedges()), ("GENERIC-CLAIM", c.generic_claims()),
                          ("BLAME-CUE", c.blame_cues()), ("INITIATIVE-VERB", c.initiative_verbs())]:
        for m in matches:
            add(pred, qid, m.phrase, m.at_ms, span=m.span)
    return facts
