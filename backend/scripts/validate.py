"""Validation (PLAN §7): compare STARlight with human ratings. See validation/README.md.

    python scripts/validate.py form --rater AB     empty rating form
    python scripts/validate.py run                 STARlight's ratings of the recordings
    python scripts/validate.py compare             agreement, kappa, follow-ups, speed
    python scripts/validate.py star-sheet          empty STAR label sheet
    python scripts/validate.py star                precision and recall per STAR label
"""

from __future__ import annotations

import argparse
import csv
import itertools
import random
import statistics
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from starlight.content.star import LABELS, StarSegmenter
from starlight.controller import SessionController
from starlight.core import AnswerTurn, AudioClip, PlannedQuestion, Session, Transcript
from starlight.feedback.item import CRITERIA
from starlight.pipeline import analyze_session
from starlight.planner.bank import QuestionBank

ROOT = Path(__file__).resolve().parents[2] / "validation"
LEVELS = ("needs-work", "adequate", "strong")
AUDIO_TYPES = (".webm", ".ogg", ".m4a", ".mp4", ".wav")
# What each follow-up rule asks for, in the codes the raters use.
FOLLOWUP_CODES = {"R30": "expand", "R10": "repeat-question", "R9": "specific-example",
                  "R34": "specific-example", "R6": "ownership", "R7": "outcome",
                  "R8": "evidence", "R36": "lesson"}
CODES = ("none", *dict.fromkeys(FOLLOWUP_CODES.values()))
STAR_LABELS = (*LABELS, "none")
SMALL = 30                 # below this many ratings a kappa says very little


class ValidationError(Exception):
    pass


# -------------------------------------------------------------------- metrics


def agreement(pairs: Sequence[tuple[str, str]]) -> float | None:
    return sum(a == b for a, b in pairs) / len(pairs) if pairs else None


def weighted_kappa(pairs: Sequence[tuple[str, str]],
                   levels: Sequence[str] = LEVELS) -> float | None:
    """Cohen's kappa with linear weights. None if it is undefined (no variation)."""
    n, k = len(pairs), len(levels) - 1
    if n == 0:
        return None
    at = {level: i for i, level in enumerate(levels)}
    observed = sum(abs(at[a] - at[b]) / k for a, b in pairs) / n
    left, right = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    expected = sum(left[a] * right[b] * abs(at[a] - at[b]) / k
                   for a in levels for b in levels) / n ** 2
    return 1 - observed / expected if expected else None


def precision_recall(pairs: Sequence[tuple[str, str]], label: str
                     ) -> tuple[float | None, float | None, int]:
    """(precision, recall, how often humans used the label) over (system, human) pairs."""
    hit = sum(s == h == label for s, h in pairs)
    said = sum(s == label for s, _ in pairs)
    meant = sum(h == label for _, h in pairs)
    return hit / said if said else None, hit / meant if meant else None, meant


# -------------------------------------------------------------------- files


def load_samples(root: Path) -> list[dict]:
    return yaml.safe_load((root / "samples.yaml").read_text(encoding="utf-8"))["samples"]


def audio_of(root: Path, sample: str) -> Path | None:
    return next((p for ext in AUDIO_TYPES
                 if (p := root / "audio" / f"{sample}{ext}").exists()), None)


def recorded(root: Path) -> list[dict]:
    found = [s for s in load_samples(root) if audio_of(root, s["id"])]
    if not found:
        raise ValidationError(f"no recordings in {root / 'audio'}")
    return found


def write_csv(path: Path, fields: Sequence[str], rows: Sequence[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fields)
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        raise ValidationError(f"{path.name} does not exist yet")
    with path.open(newline="", encoding="utf-8-sig") as f:      # Excel adds a BOM
        return [{k: (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(f)]


def new_file(path: Path) -> Path:
    if path.exists():
        raise ValidationError(f"{path.name} already exists; move it away first")
    return path


def read_ratings(path: Path) -> dict[str, dict]:
    """Completed rows by sample. Unrated rows are skipped, half-filled ones are an error."""
    out = {}
    for row in read_csv(path):
        values = {c: row[c].lower() for c in CRITERIA}
        followup = row["followup"].lower()
        if not any(values.values()) and not followup:
            continue
        bad = [f"{c}={v!r}" for c, v in values.items() if v not in LEVELS]
        if followup not in CODES:
            bad.append(f"followup={followup!r}")
        if bad:
            raise ValidationError(f"{path.name}, {row['sample']}: {', '.join(bad)}")
        if row["sample"] in out:
            raise ValidationError(f"{path.name}: {row['sample']} is listed twice")
        out[row["sample"]] = {**values, "followup": followup}
    return out


# -------------------------------------------------------------------- commands


def make_form(root: Path, rater: str) -> Path:
    """Samples in a random order, so the design order gives nothing away."""
    bank = {q.id: q for q in QuestionBank.load()}
    samples = recorded(root)
    random.Random(rater).shuffle(samples)
    path = new_file(root / f"ratings_{rater}.csv")
    write_csv(path, ["sample", "question", *CRITERIA, "followup", "comment"], [
        {"sample": s["id"], "question": question_text(bank[s["question"]])} for s in samples])
    return path


def question_text(question) -> str:
    return question.render({"role": "software engineer", "company": "the company"})


def run_system(root: Path, controller: SessionController,
               live: Callable[[AudioClip], Transcript],
               post: Callable[[AudioClip], Transcript]) -> Path:
    """Live pass for the follow-up and its timing, post-session pass for the ratings."""
    bank = {q.id: q for q in QuestionBank.load()}
    (root / "transcripts").mkdir(exist_ok=True)
    samples = recorded(root)
    live(AudioClip(audio_of(root, samples[0]["id"])))          # warm-up, not measured
    rows = []
    for s in samples:
        question = bank[s["question"]]
        session = Session(None, "panel", 60)
        session.add_question(PlannedQuestion("q1", question_text(question), question.competency,
                                             600_000))
        clip = AudioClip(audio_of(root, s["id"]))
        turn = AnswerTurn("q1.0", "q1", question.text, clip)
        started = time.perf_counter()
        turn.transcript = live(clip)
        duration = clip.duration_ms()
        decision = controller.finish_turn(session, turn, question_elapsed_ms=duration,
                                          time_left_ms=session.duration_ms - duration)
        decision_ms = (time.perf_counter() - started) * 1000
        turn.transcript = post(clip)
        turn.transcript.write(root / "transcripts" / f"{s['id']}.json")
        engine = analyze_session(session, controller.kb, controller.nlp)
        ratings = {c: f.args[2] for c in CRITERIA
                   if (f := engine.wm.first(("RATING", "q1", c, "?_")))}
        rows.append({"sample": s["id"], **{c: ratings.get(c, "") for c in CRITERIA},
                     "followup": FOLLOWUP_CODES.get(decision.rule_id or "", "none")
                     if decision.action == "followup" else "none",
                     "rule": decision.rule_id or "", "audio_s": round(duration / 1000, 1),
                     "decision_ms": round(decision_ms),
                     "issues": " ".join(sorted(str(f.args[2]) for f in engine.wm.facts("ISSUE")))})
        print(f"{s['id']}: " + ", ".join(f"{c} {rows[-1][c] or '-'}" for c in CRITERIA)
              + f"; follow-up {rows[-1]['followup']}; {decision_ms / 1000:.1f} s", flush=True)
    path = root / "system_ratings.csv"
    write_csv(path, list(rows[0]), rows)
    return path


def compare(root: Path) -> str:
    system = {r["sample"]: r for r in read_csv(root / "system_ratings.csv")}
    raters = {p.stem.removeprefix("ratings_"): read_ratings(p)
              for p in sorted(root.glob("ratings_*.csv"))}
    raters = {name: rows for name, rows in raters.items() if rows}
    if not raters:
        raise ValidationError("no filled-in ratings_*.csv")

    lines = ["# Validation results", "",
             f"{len(system)} recordings, {len(raters)} rater(s): "
             + ", ".join(f"{name} rated {len(rows)}" for name, rows in raters.items()) + ".", ""]

    tuned = [s["id"] for s in load_samples(root) if s.get("tuned_on") and s["id"] in system]
    if tuned:
        lines += [(f"Rules were changed after looking at {', '.join(tuned)}, so agreement on "
                   f"{'it' if len(tuned) == 1 else 'them'} is not an independent test."), ""]

    def table(title: str, pairs: dict[str, list[tuple[str, str]]]) -> list[str]:
        out = [f"## {title}", "", "| Criterion | n | Exact agreement | Weighted kappa |",
               "|---|---:|---:|---:|"]
        for c, ps in pairs.items():
            out.append(f"| {c} | {len(ps)} | {percent(agreement(ps))} | "
                       f"{number(weighted_kappa(ps))} |")
        every = [p for ps in pairs.values() for p in ps]
        return [*out, (f"| **all** | {len(every)} | {percent(agreement(every))} | "
                      f"{number(weighted_kappa(every))} |"), ""]

    for name, rows in raters.items():
        shared = [s for s in rows if s in system]
        lines += table(f"STARlight and {name}", {
            c: [(system[s][c], rows[s][c]) for s in shared if system[s][c]] for c in CRITERIA})
        fp = [(system[s]["followup"], rows[s]["followup"]) for s in shared]
        lines += [f"Same follow-up as {name}: {percent(agreement(fp))} of {len(fp)}.", ""]
        missing = sum(not system[s][c] for s in shared for c in CRITERIA)
        if missing:
            lines += [f"STARlight gave no rating in {missing} case(s); they are left out.", ""]
    for (a, x), (b, y) in itertools.combinations(raters.items(), 2):
        shared = [s for s in x if s in y]
        lines += table(f"{a} and {b} (human agreement)",
                       {c: [(x[s][c], y[s][c]) for s in shared] for c in CRITERIA})

    lines += ["## Where STARlight and a rater differ", "",
              "| Sample | Rater | Criterion | STARlight | Rater | STARlight's issues |",
              "|---|---|---|---|---|---|"]
    for name, rows in raters.items():
        for s, r in sorted(rows.items()):
            if s in system:
                lines += [f"| {s} | {name} | {c} | {system[s][c] or '-'} | {r[c]} | "
                          f"{system[s]['issues']} |"
                          for c in (*CRITERIA, "followup") if system[s][c] != r[c]]
    times = [int(r["decision_ms"]) for r in system.values()]
    lines += ["", "## Speed", "",
              (f"Follow-up decision (transcription + rules): median "
              f"{statistics.median(times) / 1000:.1f} s, maximum {max(times) / 1000:.1f} s; "
              f"{sum(t <= 5_000 for t in times)} of {len(times)} within the 5 s target."), "",
              "## Reading these numbers", "",
              "Kappa: 0 is chance level, 1 is perfect; n/a means nobody varied their ratings."]
    if max(len(r) for r in raters.values()) < SMALL:
        lines.append(f"There are fewer than {SMALL} recordings per rater, so every number here "
                     "is a rough indication, not a measurement.")
    return "\n".join(lines) + "\n"


def percent(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.0%}"


def number(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.2f}"


def saved_transcripts(root: Path) -> dict[str, Transcript]:
    paths = sorted((root / "transcripts").glob("*.json"))
    if not paths:
        raise ValidationError("no transcripts; run `validate.py run` first")
    return {p.stem: Transcript.load(p) for p in paths}


def star_sheet(root: Path) -> Path:
    path = new_file(root / "star_labels.csv")
    write_csv(path, ["sample", "index", "sentence", "label"], [
        {"sample": name, "index": s.index, "sentence": s.text}
        for name, t in saved_transcripts(root).items() for s in t.sentences()])
    return path


def star_accuracy(root: Path, nlp) -> str:
    system = {(name, str(x.sentence.index)): x for name, t in saved_transcripts(root).items()
              for x in StarSegmenter(t, nlp).label_sentences()}
    pairs = []
    for row in read_csv(root / "star_labels.csv"):
        label = row["label"].lower()
        if not label:
            continue
        if label not in STAR_LABELS:
            raise ValidationError(f"star_labels.csv, {row['sample']} {row['index']}: {label!r}")
        x = system.get((row["sample"], row["index"]))
        if x is None or x.sentence.text != row["sentence"]:
            raise ValidationError(f"star_labels.csv, {row['sample']} {row['index']}: the "
                                  "transcript has changed since the sheet was made")
        pairs.append((x.label or "none", label))
    if not pairs:
        raise ValidationError("star_labels.csv has no labels yet")
    lines = ["# STAR label accuracy", "",
             (f"{len(pairs)} hand-labelled sentences; {percent(agreement(pairs))} labelled the "
             "same."), "", "| Label | Sentences | Precision | Recall |", "|---|---:|---:|---:|"]
    for label in STAR_LABELS:
        p, r, n = precision_recall(pairs, label)
        lines.append(f"| {label} | {n} | {percent(p)} | {percent(r)} |")
    return "\n".join(lines) + "\n"


# -------------------------------------------------------------------- command line


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", type=Path, default=ROOT)
    sub = ap.add_subparsers(dest="command", required=True)
    form = sub.add_parser("form")
    form.add_argument("--rater", required=True, help="initials")
    for name in ("run", "compare", "star-sheet", "star"):
        sub.add_parser(name)
    args = ap.parse_args(argv)
    try:
        command(args)
    except ValidationError as e:
        print(f"validate: {e}", file=sys.stderr)
        return 2
    return 0


def command(args: argparse.Namespace) -> None:
    root = args.dir
    match args.command:
        case "form":
            if not args.rater.isalnum():
                raise ValidationError("--rater must be letters and digits")
            print(f"→ {make_form(root, args.rater)}")
        case "run":
            recorded(root)                       # fail before loading any model
            from starlight.speech.transcriber import SpeechTranscriber

            print(f"→ {run_system(root, SessionController.load(),
                                  SpeechTranscriber.live().transcribe,
                                  SpeechTranscriber.post_session().transcribe)}")
        case "compare":
            text = compare(root)
            (root / "results.md").write_text(text, encoding="utf-8")
            print(text)
        case "star-sheet":
            print(f"→ {star_sheet(root)}")
        case "star":
            import spacy

            text = star_accuracy(root, spacy.load("en_core_web_md"))
            (root / "star-accuracy.md").write_text(text, encoding="utf-8")
            print(text)


if __name__ == "__main__":
    sys.exit(main())
