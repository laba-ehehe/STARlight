"""M5 STAR segmentation: label each sentence Situation / Task / Action / Result.

Every label gets a score from cue phrases (lexicons.yaml → star_cues), grammar
(spaCy) and position in the answer. The best label wins if it reaches MIN_SCORE;
otherwise the sentence stays unlabeled, so an off-topic answer does not get a
Result segment only because it has a last sentence.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from ..core import Sentence, TimeSpan, Transcript
from ..lexicon import Lexicon

LABELS = ("situation", "task", "action", "result")     # ties go to the earlier label

CUE = 1.25                 # per cue phrase, at most MAX_CUES; outweighs any one other feature
MAX_CUES = 2
FIRST_PERSON_ACTION = 1.0  # "I wrote …", "we'd split …"
STATE = 0.5                # "our database was failing", "we had two weeks"
OPENING_TIME = 0.5         # the sentence opens with a time: "Last spring, …"
NUMBER = 0.5               # a quantity in the second half (or a very short answer)
POSITION = 0.5             # first quarter → situation, last quarter → result
MIN_SCORE = 0.75           # position alone, or one weak grammar feature, is not enough

_NUMBER_ENTS = {"CARDINAL", "PERCENT", "MONEY", "TIME", "QUANTITY"}
_FIRST_PERSON = {"i", "we"}
_UNREAL = {"would", "should", "'d", "’d"}
_STATIVE = {"be", "have", "need", "want", "like", "know", "think", "feel", "enjoy", "love",
            "believe", "hope", "learn"}     # learning is reflection: a result, not an action


@dataclass(frozen=True)
class SentenceLabel:
    sentence: Sentence
    label: str | None
    scores: dict[str, float]
    evidence: tuple[str, ...]       # why: "situation: cue 'last year'", "action: I wrote"
    turn: int = 0
    sets_scene: bool = False        # says when or where, not only that something "was hard"


@dataclass(frozen=True)
class Segment:
    """Consecutive sentences of one turn with the same label."""

    label: str
    index: int
    sentences: tuple[Sentence, ...]
    sets_scene: bool = False

    @property
    def span(self) -> TimeSpan:
        return TimeSpan(self.sentences[0].span.start_ms, self.sentences[-1].span.end_ms)

    @property
    def text(self) -> str:
        return " ".join(s.text for s in self.sentences)


class StarSegmenter:
    def __init__(self, turns: Transcript | Sequence[Transcript], nlp: Any,
                 lexicon: Lexicon | None = None) -> None:
        self.turns = [turns] if isinstance(turns, Transcript) else list(turns)
        self.nlp = nlp
        self.lexicon = lexicon or Lexicon.default()
        self._labels: list[SentenceLabel] | None = None

    def label_sentences(self) -> list[SentenceLabel]:
        if self._labels is None:
            sentences = [(i, s) for i, t in enumerate(self.turns) for s in t.sentences()]
            self._labels = [self._label(s, turn, k, len(sentences))
                            for k, (turn, s) in enumerate(sentences)]
        return self._labels

    def segments(self) -> list[Segment]:
        out: list[Segment] = []
        group: list[SentenceLabel] = []

        def close() -> None:
            if group and group[0].label:
                out.append(Segment(group[0].label, len(out), tuple(g.sentence for g in group),
                                   any(g.sets_scene for g in group)))
            group.clear()

        for item in self.label_sentences():
            if group and (item.label, item.turn) != (group[0].label, group[0].turn):
                close()
            group.append(item)
        close()
        return out

    # ---------------------------------------------------------------- scoring

    def _label(self, sentence: Sentence, turn: int, k: int, n: int) -> SentenceLabel:
        scores = dict.fromkeys(LABELS, 0.0)
        why: list[str] = []

        def add(label: str, points: float, reason: str) -> None:
            scores[label] += points
            why.append(f"{label}: {reason}")

        sets_scene = False
        for label in LABELS:
            for m in self.lexicon.find(sentence.words, "star_cues", label)[:MAX_CUES]:
                add(label, CUE, f"cue '{m.phrase}'")
                sets_scene |= label == "situation"

        doc = self.nlp(sentence.text)
        verbs = action_verbs(doc)
        hypothetical = any(conditional for *_, conditional in verbs)
        if verbs:
            subj, verb, _ = verbs[0]
            add("action", FIRST_PERSON_ACTION, f"{subj.text} {verb.text}")
        if past_state(doc):
            add("situation", STATE, "past state")
        if any(e.label_ == "DATE" and e.start <= 1 for e in doc.ents):
            add("situation", OPENING_TIME, "opens with a time")
            sets_scene = True
        if (n < 3 or k >= n / 2) and not unreal(doc):
            number = next((e.text for e in doc.ents if is_number(e)), None)
            if number:
                add("result", NUMBER, f"number '{number}'")
        # Very short answers have no meaningful position.
        if n >= 3 and k < max(1, n / 4):
            add("situation", POSITION, "early in the answer")
        elif n >= 3 and k >= n - max(1, n / 4):
            add("result", POSITION, "late in the answer")
            # "We won second place" / "the launch failed" at the end is an outcome.
            for section in () if hypothetical else ("result_evidence", "negative_outcomes"):
                for m in self.lexicon.find(sentence.words, section)[:1]:
                    add("result", CUE, f"outcome '{m.phrase}'")

        best = max(LABELS, key=lambda label: scores[label])
        return SentenceLabel(sentence, best if scores[best] >= MIN_SCORE else None,
                             scores, tuple(why), turn, sets_scene)


# -------------------------------------------------------------------- grammar


def is_number(ent: Any) -> bool:
    """A quantity with an actual number in it ("late nights" is a TIME entity without one)."""
    return ent.label_ in _NUMBER_ENTS and any(t.like_num or t.pos_ == "NUM" for t in ent)


def subject(verb: Any) -> Any | None:
    """The verb's subject; a conjoined verb ("I wrote X and tested Y") shares it."""
    while True:
        subjects = [c for c in verb.children if c.dep_ in {"nsubj", "nsubjpass"}]
        if subjects:
            return subjects[-1]     # spaCy may attach both parts of "my teammate and I"
        if verb.dep_ != "conj" or verb.head.pos_ not in {"VERB", "AUX"}:
            return None
        verb = verb.head


def action_verbs(doc: Any) -> list[tuple[Any, Any, bool]]:
    """(subject, verb, conditional) for first-person events: "I wrote", "I would write"."""
    out = []
    for tok in doc:
        if tok.pos_ != "VERB" or tok.lemma_ in _STATIVE:
            continue
        subj = subject(tok)
        if subj is None or not any(t.lower_ in _FIRST_PERSON for t in (subj, *subj.conjuncts)):
            continue
        conditional = _conditional(tok)
        if conditional or tok.tag_ == "VBD":
            out.append((subj, tok, conditional))
    return out


def past_state(doc: Any) -> bool:
    """Main clause describes a past state: "was failing", "we had", "there were"."""
    for root in (t for t in doc if t.dep_ == "ROOT"):
        if root.tag_ == "VBD" and root.lemma_ in {"be", "have"}:
            return True
        if root.tag_ == "VBG" and any(c.lemma_ == "be" and c.tag_ == "VBD"
                                      for c in root.children):
            return True
    return False


def unreal(doc: Any) -> bool:
    """The main clause says what would or should happen, so a number in it is no outcome."""
    return any(c.dep_ == "aux" and c.tag_ == "MD" and c.lower_ in _UNREAL
               for root in doc if root.dep_ == "ROOT" for c in root.children)


def _conditional(verb: Any) -> bool:
    """"would" / "'d" on the verb, or on the verb it is conjoined with."""
    while True:
        if any(c.dep_ == "aux" and c.tag_ == "MD" and c.lower_ in {"would", "'d", "’d"}
               for c in verb.children):
            return True
        if any(c.dep_ in {"nsubj", "nsubjpass"} for c in verb.children):
            return False            # its own subject: a separate clause
        if verb.dep_ != "conj":
            return False
        verb = verb.head
