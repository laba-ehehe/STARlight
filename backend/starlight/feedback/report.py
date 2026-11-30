"""M7 SessionReport: the full session description, as JSON or MPEG-7-style XML."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from functools import cache
from pathlib import Path
from typing import Any

import jsonschema

from ..content.analyzer import ContentAnalyzer
from ..core import AnswerTurn, InferenceEngine, Session, Transcript
from ..pipeline import transcripts_for
from ..speech.delivery import DeliveryAnalyzer
from .generator import FeedbackGenerator
from .item import CRITERIA

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schema" / "session-description.schema.json"


@cache
def schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


class SessionReport:
    """engine: the result of pipeline.analyze_session(session, ...)."""

    def __init__(self, session: Session, engine: InferenceEngine, nlp: Any) -> None:
        self.session = session
        self.engine = engine
        self.nlp = nlp
        self.generator = FeedbackGenerator(engine, session)
        self._json: dict | None = None

    def to_json(self) -> dict:
        """The session description. Raises jsonschema.ValidationError if it is malformed."""
        if self._json is None:
            d = self.session.to_description()
            s = d["session"]
            s["status"] = "done"
            for q in s["questions"]:
                self._describe_question(q)
            s["patterns"] = [i.to_dict() for i in self.generator.patterns()]
            d = json.loads(json.dumps(d))           # plain JSON types only
            jsonschema.validate(d, schema())
            self._json = d
        return self._json

    def to_xml(self) -> str:
        root = _element("SessionDescription", self.to_json())
        ET.indent(root)
        return ET.tostring(root, encoding="unicode", xml_declaration=True) + "\n"

    # ---------------------------------------------------------------- parts

    def _describe_question(self, q: dict) -> None:
        qid = q["id"]
        turns = transcripts_for(self.session, qid)
        if not turns:
            return
        content = ContentAnalyzer(turns, self.nlp, question=q["text"],
                                  competency=q["competency"])
        for described, turn in zip(q["answers"], self.session.answers_for(qid), strict=True):
            if turn.transcript is not None:
                described["segments"] = self._segments(content, turn)
                described["descriptors"] = self._descriptors(turn.transcript)
        # These are measured over the whole answer, so they go on its first turn.
        first = next(a for a in q["answers"] if "descriptors" in a)
        first["descriptors"].update(self._content_descriptors(content))
        q["ratings"] = self.generator.ratings(qid)
        q["rating_explanations"] = {c: e for c in CRITERIA
                                    if (e := self.generator.explain_rating(qid, c))}
        q["feedback"] = [i.to_dict() for i in self.generator.build(qid)]

    @staticmethod
    def _segments(content: ContentAnalyzer, turn: AnswerTurn) -> list[dict]:
        span = turn.transcript.span
        return [{"label": s.label, "index": s.index, "span": s.span.to_dict(), "text": s.text}
                for s in content.segments
                if span and span.start_ms <= s.span.start_ms <= span.end_ms]

    def _descriptors(self, transcript: Transcript) -> dict:
        d = DeliveryAnalyzer(transcript, nlp=self.nlp)
        hedges = d.lexicon.find(transcript.words, "hedges")
        return {
            "duration_s": round(d.duration_ms() / 1000, 1),
            "word_count": d.word_count(),
            "pace_wpm": round(d.pace_wpm()),
            "filler_rate": round(d.filler_rate(), 2),
            "fillers": [{"text": m.phrase, "span": m.span.to_dict()} for m in d.filler_events()],
            "long_pauses": [{"text": f"{p.ms / 1000:.1f} s", "span": p.span.to_dict()}
                            for p in d.long_pauses()],
            "hedges": [{"text": m.phrase, "span": m.span.to_dict()} for m in hedges],
        }

    @staticmethod
    def _content_descriptors(content: ContentAnalyzer) -> dict:
        out: dict[str, float] = {"action_share": round(content.share("action"), 2),
                                 "relevance": round(content.relevance(), 2)}
        if pronouns := content.pronoun_ratio():
            out["pronoun_ratio"] = round(pronouns[0], 2)
        if conditional := content.conditional_share():
            out["conditional_share"] = round(conditional[0], 2)
        return out


# -------------------------------------------------------------------- XML

# Element names of the items of each list.
_ITEM_NAMES = {
    "questions": "Question", "answers": "Answer", "segments": "Segment", "words": "Word",
    "feedback": "FeedbackItem", "patterns": "Pattern", "fillers": "Filler",
    "long_pauses": "LongPause", "hedges": "Hedge", "because": "Because", "markers": "Marker",
    "followup_decisions": "FollowUpDecision", "cues": "Cue", "reasons": "Reason", "args": "Arg",
}
_ILLEGAL = re.compile("[^\t\n\r -퟿-�\U00010000-\U0010ffff]")


def _element(name: str, value: Any) -> ET.Element:
    """Scalars of an object become attributes; text, objects and lists become children."""
    el = ET.Element(name)
    if isinstance(value, dict):
        for key, v in value.items():
            if v is None:
                continue
            if key in {"text", "w", "tip", "prompt"}:
                if key == "w":
                    el.text = _text(v)
                else:
                    el.append(_element(_camel(key), v))
            elif key == "span":
                el.append(ET.Element("MediaTime", {k: str(x) for k, x in v.items()}))
            elif isinstance(v, (dict, list)):
                el.append(_element(_camel(key), v) if isinstance(v, dict)
                          else _list(key, v))
            else:
                el.set(key, _text(v))
    else:
        el.text = _text(value)
    return el


def _list(key: str, items: list) -> ET.Element:
    el = ET.Element(_camel(key))
    el.extend(_element(_ITEM_NAMES.get(key, "Item"), item) for item in items)
    return el


def _camel(key: str) -> str:
    return "".join(part.capitalize() for part in key.split("_"))


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return _ILLEGAL.sub("", str(value))
