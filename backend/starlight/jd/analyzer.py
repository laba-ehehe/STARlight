"""M1 JobDescriptionAnalyzer: a job description → JD-CUE and EARLY-CAREER-CUE facts.

Cues match surface forms and spaCy lemmas, so "debugging" and "managed" count for
"debug" and "manage". Hyphens do not matter ("cross functional" = "cross-functional").
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ..core import Fact, TextDocument
from ..core.media import Cue
from ..lexicon import Lexicon, tokens

SOURCE = "M1"
EARLY_CAREER = "early_career"


class JobDescriptionAnalyzer:
    def __init__(self, nlp: Any, lexicon: Lexicon | None = None) -> None:
        self.nlp = nlp
        self.lexicon = lexicon or Lexicon.default()

    @staticmethod
    def parse(source: str | Path) -> TextDocument:
        """A Path (.pdf or text file) or the pasted text itself."""
        doc = TextDocument(path=source) if isinstance(source, Path) else TextDocument(source)
        return doc.open()

    def competency_cues(self, doc: TextDocument) -> list[Cue]:
        """Every cue in the text, in order."""
        stream = self._stream(doc.text)
        cues = [cue for competency, phrases in self.lexicon["competencies"].items()
                for cue in self._match(doc.text, stream, competency, phrases)]
        return sorted(cues, key=lambda c: (c.start, c.end))

    def extract_competencies(self, doc: TextDocument) -> list[Fact]:
        """JD-CUE per distinct (competency, cue) and EARLY-CAREER-CUE facts."""
        keys = dict.fromkeys((c.competency, c.cue) for c in self.competency_cues(doc))
        early = dict.fromkeys(c.cue for c in self._match(
            doc.text, self._stream(doc.text), EARLY_CAREER, self.lexicon[EARLY_CAREER]))
        return [*(Fact.of("JD-CUE", competency, cue, source=SOURCE) for competency, cue in keys),
                *(Fact.of("EARLY-CAREER-CUE", cue, source=SOURCE) for cue in early)]

    # ---------------------------------------------------------------- matching

    def _stream(self, text: str) -> list[tuple[set[str], int, int]]:
        """(normalized forms, start, end) per word."""
        out = []
        for tok in self.nlp(text):
            parts = tokens(tok.text)
            if len(parts) == 1:
                out.append(({parts[0], tok.lemma_.lower(), self._verb_lemma(tok)},
                            tok.idx, tok.idx + len(tok.text)))
        return out

    def _verb_lemma(self, tok: Any) -> str:
        """"debugging" is often tagged as a noun; look up its verb lemma as well."""
        word = tok.lower_
        if not word.endswith("ing") or tok.pos_ == "VERB":
            return word
        stem = word.removesuffix("ing")
        known = self._cue_words
        for form in (stem, stem + "e", stem[:-1]):      # testing, managing, debugging
            if form in known:
                return form
        return word

    @property
    def _cue_words(self) -> set[str]:
        return {t for phrases in self.lexicon["competencies"].values()
                for p in phrases for t in tokens(p)}

    @staticmethod
    def _match(text: str, stream: list[tuple[set[str], int, int]], competency: str,
               phrases: Iterable[str]) -> list[Cue]:
        options = sorted(((tokens(p), p) for p in phrases), key=lambda o: -len(o[0]))
        out: list[Cue] = []
        k = 0
        while k < len(stream):
            for toks, phrase in options:
                window = stream[k:k + len(toks)]
                if len(window) == len(toks) and all(
                        t in forms for t, (forms, _, _) in zip(toks, window, strict=True)):
                    start, end = window[0][1], window[-1][2]
                    out.append(Cue(competency, phrase, text[start:end], start, end))
                    k += len(toks) - 1
                    break
            k += 1
        return out
