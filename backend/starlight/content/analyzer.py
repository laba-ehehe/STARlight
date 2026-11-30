"""M5 content measures over one answer (all of its turns), built on the STAR segments."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Any

from ..core import Sentence, TimeSpan, Transcript
from ..lexicon import Lexicon, PhraseMatch, tokens
from .star import Segment, StarSegmenter, action_verbs, is_number, unreal

NO_I = 99                      # PRONOUN-RATIO when "we" is said and "I" never is
OPENING_SHARE = 0.2            # R5 looks at the first 20 % of the words
CUES_FOR_FULL_OVERLAP = 2      # distinct cue words that make an answer clearly on topic
EVENTS_FOR_FULL_STORY = 4      # first-person event verbs that make it clearly a story

_ROLE = re.compile(r"\b(i was (a|an|the|on|in)|as (a|an|the) [\w-]+)\b", re.IGNORECASE)
_HABIT = re.compile(r"^(every|each|daily|weekly|monthly)\b", re.IGNORECASE)
# Words of the question that say nothing about its topic.
_QUESTION_STOP = {"tell", "describe", "give", "share", "walk", "talk", "time", "example",
                  "situation", "something", "someone", "work", "have", "go", "take", "do"}


@dataclass(frozen=True)
class Evidence:
    """A piece of text with its place on the timeline."""

    text: str
    span: TimeSpan


class ContentAnalyzer:
    """question: the question's text; competency: its competency id."""

    def __init__(self, turns: Transcript | Sequence[Transcript], nlp: Any, *,
                 question: str = "", competency: str = "",
                 lexicon: Lexicon | None = None) -> None:
        self.turns = [turns] if isinstance(turns, Transcript) else list(turns)
        self.nlp = nlp
        self.question = question
        self.competency = competency
        self.lexicon = lexicon or Lexicon.default()
        self.star = StarSegmenter(self.turns, nlp, self.lexicon)

    # ---------------------------------------------------------------- structure

    @cached_property
    def segments(self) -> list[Segment]:
        return self.star.segments()

    @cached_property
    def sentences(self) -> list[Sentence]:
        return [s for t in self.turns for s in t.sentences()]

    @cached_property
    def _docs(self) -> list[Any]:
        return [self.nlp(s.text) for s in self.sentences]

    @cached_property
    def span(self) -> TimeSpan | None:
        return TimeSpan.cover(s.span for s in self.sentences)

    def in_label(self, label: str) -> list[Sentence]:
        return [s for seg in self.segments if seg.label == label for s in seg.sentences]

    def label_span(self, label: str) -> TimeSpan | None:
        return TimeSpan.cover(s.span for s in self.in_label(label))

    def share(self, label: str) -> float:
        """Share of the answer's words spoken in segments with this label."""
        total = _count(self.sentences)
        return _count(self.in_label(label)) / total if total else 0.0

    def story_count(self) -> int:
        """A new story starts at a Situation that comes after an Action or Result and says
        when or where it happened ("it was hard at first" only adds to the same story)."""
        stories, told = 0, False
        for seg in self.segments:
            if seg.label == "situation":
                if stories == 0 or (told and seg.sets_scene):
                    stories += 1
                    told = False
            elif seg.label in {"action", "result"}:
                told = True
        return stories

    # ---------------------------------------------------------------- measures

    def context_in_opening(self) -> tuple[bool, TimeSpan | None]:
        """Does the opening (first 20 % of words, at least one sentence) set time/place/role?"""
        opening, seen, total = [], 0, _count(self.sentences)
        for s, doc in zip(self.sentences, self._docs, strict=True):
            if opening and seen >= OPENING_SHARE * total:
                break
            opening.append((s, doc))
            seen += _count([s])
        span = TimeSpan.cover(s.span for s, _ in opening)
        return any(self._has_context(s, doc) for s, doc in opening), span

    def _has_context(self, sentence: Sentence, doc: Any) -> bool:
        if any(t.lower_ == "if" for t in doc):          # "if I was on a team" is not a setting
            return False
        if self.lexicon.find(sentence.words, "star_cues", "situation"):
            return True
        if _ROLE.search(sentence.text):
            return True
        return any((e.label_ == "DATE" and not _HABIT.match(e.text))
                   or (e.label_ in {"ORG", "GPE", "FAC"} and e.root.dep_ == "pobj"
                       and e.root.head.lower_ in {"at", "for", "with"})
                   for e in doc.ents)

    def pronoun_ratio(self) -> tuple[float, TimeSpan] | None:
        """"we" words per "I" word in the Action (in the whole answer if there is none)."""
        scope = self.in_label("action") or self.sentences
        words = [part for s in scope for w in s.words for t in tokens(w.text)
                 for part in t.split("'")[:1]]
        groups = self.lexicon["pronouns"]
        i = sum(w in {p.lower() for p in groups["first_singular"]} for w in words)
        we = sum(w in {p.lower() for p in groups["first_plural"]} for w in words)
        if not i and not we:
            return None
        return (we / i if i else float(NO_I)), TimeSpan.cover(s.span for s in scope)

    def conditional_share(self) -> tuple[float, TimeSpan] | None:
        """Share of first-person event verbs that are conditional ("I would call")."""
        total, conditional, spans = 0, 0, []
        for s, doc in zip(self.sentences, self._docs, strict=True):
            verbs = action_verbs(doc)
            total += len(verbs)
            hypothetical = sum(cond for _, _, cond in verbs)
            conditional += hypothetical
            if hypothetical:
                spans.append(s.span)
        if not total:
            return None
        return conditional / total, TimeSpan.cover(spans) or self.span

    def relevance(self) -> float:
        """0.6 × cue overlap + 0.4 × events told, both 0..1.

        Vector similarity (PLAN §5) is not used: on the fixtures it scored an off-topic
        answer as high as a good one. The score is deliberately lenient: an on-topic
        story without any cue word still passes R10's 0.3, at the price of missing
        an off-topic answer that tells some other story.
        """
        events = sum(len(action_verbs(doc)) for doc in self._docs)
        overlap = min(1.0, len(self.topic_cues()) / CUES_FOR_FULL_OVERLAP)
        return 0.6 * overlap + 0.4 * min(1.0, events / EVENTS_FOR_FULL_STORY)

    def topic_cues(self) -> list[str]:
        """Distinct topic words of the question and its competency found in the answer."""
        answer = _lemma_text(t for doc in self._docs for t in doc)
        cues = set(self.lexicon["competencies"].get(self.competency, ()))
        cues |= set(self.lexicon["relevance_cues"].get(self.competency, ()))
        cues |= {t.lemma_.lower() for t in self.nlp(self.question)
                 if t.pos_ in {"NOUN", "VERB", "ADJ"} and not t.is_stop
                 and t.lemma_.lower() not in _QUESTION_STOP}
        normal = {" ".join(tokens(c)) for c in cues}
        return sorted(c for c in normal if f" {c} " in answer)

    # ---------------------------------------------------------------- evidence

    def quantified_results(self) -> list[Evidence]:
        result = {s.span for s in self.in_label("result")}
        out = []
        for s, doc in zip(self.sentences, self._docs, strict=True):
            if s.span in result and not unreal(doc):
                out += [Evidence(e.text, _char_span(s, e.start_char, e.end_char))
                        for e in doc.ents if is_number(e) and e.text.lower() != "one"]
        return out

    def reactions(self) -> list[PhraseMatch]:
        return self._find("result_evidence", self.in_label("result"))

    def negative_outcomes(self) -> list[PhraseMatch]:
        return self._find("negative_outcomes", self.in_label("result"))

    def hedges(self) -> list[PhraseMatch]:
        return self._find("hedges", self.sentences)

    def generic_claims(self) -> list[PhraseMatch]:
        return self._find("generic_claims", self.sentences)

    def blame_cues(self) -> list[PhraseMatch]:
        return self._find("blame_cues", self.sentences)

    def reflection(self) -> Evidence | None:
        for s in self.sentences:
            if self._find("reflection", [s]):
                return Evidence(s.text, s.span)
        return None

    def initiative_verbs(self) -> list[PhraseMatch]:
        """Initiative verbs in the Action whose subject is (or includes) "I"."""
        action = {s.span for s in self.in_label("action")}
        out = []
        for s, doc in zip(self.sentences, self._docs, strict=True):
            if s.span not in action:
                continue
            starts = {_word_at(s, verb.idx) for subj, verb, _ in action_verbs(doc)
                      if any(t.lower_ == "i" for t in (subj, *subj.conjuncts))}
            out += [m for m in self._find("initiative_verbs", [s]) if m.start in starts]
        return out

    def _find(self, section: str, sentences: Iterable[Sentence]) -> list[PhraseMatch]:
        return [m for s in sentences for m in self.lexicon.find(s.words, section)]


# -------------------------------------------------------------------- helpers


def _count(sentences: Iterable[Sentence]) -> int:
    return sum(1 for s in sentences for w in s.words if tokens(w.text))


def _lemma_text(doc: Iterable[Any]) -> str:
    """Surface forms, then lemmas, padded with spaces for whole-word phrase search."""
    doc = list(doc)
    surface = " ".join(x for t in doc for x in tokens(t.text))
    lemmas = " ".join(x for t in doc for x in tokens(t.lemma_))
    return f" {surface} | {lemmas} "


def _word_at(sentence: Sentence, char: int) -> int:
    """Index of the word that contains this character of sentence.text."""
    pos = 0
    for i, w in enumerate(sentence.words):
        pos += len(w.text.strip()) + 1
        if char < pos:
            return i
    return len(sentence.words) - 1


def _char_span(sentence: Sentence, start: int, end: int) -> TimeSpan:
    first, last = _word_at(sentence, start), _word_at(sentence, end - 1)
    return TimeSpan(sentence.words[first].start_ms, sentence.words[last].end_ms)
