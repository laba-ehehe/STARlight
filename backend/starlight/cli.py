"""Command line: run a whole session from files.

    starlight run --jd jd.txt --format phone --duration 15 --answers a1.webm a2.webm

Each answer file (audio, or a transcript .json) answers the next prompt, whether that
is a planned question or a follow-up.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

from .controller import SessionController
from .core import FORMATS, AnswerTurn, AudioClip, Session, Transcript
from .pipeline import answer_facts

GAP_MS = 2_000            # simulated time between a prompt and the start of the answer


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except (FileNotFoundError, ValueError) as e:
        print(f"starlight: {e}", file=sys.stderr)
        return 2


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="starlight", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="plan a session, answer it from files, print the report")
    r.add_argument("--jd", required=True, type=Path, help="job description (.txt or .pdf)")
    r.add_argument("--format", choices=FORMATS, default="phone")
    r.add_argument("--duration", type=int, default=15, help="minutes, 15-60")
    r.add_argument("--role", default="")
    r.add_argument("--company", default="")
    r.add_argument("--answers", nargs="*", type=Path, default=[],
                   help="audio or transcript .json, in the order they are spoken")
    r.add_argument("--model", help="Whisper model for the live pass")
    r.add_argument("--post", action="store_true",
                   help="re-transcribe with the post-session model before the report")
    r.add_argument("--facts", action="store_true", help="print the facts of each answer")
    r.add_argument("--out", type=Path, help="write the report JSON here")
    r.add_argument("--xml", type=Path, help="write the report XML here")
    return ap


def run(args: argparse.Namespace) -> int:
    for path in [args.jd, *args.answers]:
        if not path.exists():
            raise FileNotFoundError(f"no such file: {path}")
    controller = SessionController.load()
    session, _ = controller.create_session(args.jd, args.format, args.duration,
                                           role=args.role, company=args.company)
    print_plan(session)
    if not args.answers:
        return 0

    left = run_answers(controller, session, args.answers, live_transcriber(args.model),
                       show_facts=args.facts)
    if left:
        print(f"\n(not used, the session had ended: {', '.join(p.name for p in left)})")

    transcribe = None
    if args.post and any(t.clip for t in session.answers):
        from .speech.transcriber import SpeechTranscriber

        print("\nRe-transcribing with the post-session model ...")
        transcribe = SpeechTranscriber.post_session().transcribe
    report = controller.report(session, transcribe)
    print_report(report.to_json())
    if args.out:
        args.out.write_text(json.dumps(report.to_json(), indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")
        print(f"\nJSON → {args.out}")
    if args.xml:
        args.xml.write_text(report.to_xml(), encoding="utf-8")
        print(f"XML  → {args.xml}")
    return 0


def live_transcriber(model: str | None) -> Callable[[AudioClip], Transcript]:
    """Loads Whisper on first use, so transcript files need no model."""
    def transcribe(clip: AudioClip) -> Transcript:
        from .speech.transcriber import LIVE_BEAM, SpeechTranscriber

        tr = SpeechTranscriber.shared(model, LIVE_BEAM) if model else SpeechTranscriber.live()
        return tr.transcribe(clip)
    return transcribe


def run_answers(controller: SessionController, session: Session, files: list[Path],
                transcribe: Callable[[AudioClip], Transcript], *,
                show_facts: bool = False) -> list[Path]:
    """Feed the files to the prompts in order. Returns the files left over."""
    queue = list(files)
    question = session.questions[0]
    prompt, turn_no = question.text, 0
    now = question_start = 0                   # simulated session time
    while queue:
        path = queue.pop(0)
        turn = AnswerTurn(f"{question.qid}.{turn_no}", question.qid, prompt, asked_at_ms=now)
        started = time.perf_counter()
        now = load_turn(turn, path, now + GAP_MS, transcribe)
        loaded_ms = (time.perf_counter() - started) * 1000
        print(f"\n[{turn.turn_id}] {prompt}\n  {path.name}: "
              f"{turn.transcript.text or '(no speech)'}")

        started = time.perf_counter()
        decision = controller.finish_turn(
            session, turn, question_elapsed_ms=now - question_start,
            time_left_ms=max(0, session.duration_ms - now))
        decide_ms = (time.perf_counter() - started) * 1000
        if show_facts:
            for fact in answer_facts(session, question.qid, controller.nlp):
                print(f"    {fact}")
        timing = f"transcription {loaded_ms / 1000:.1f} s, " if turn.clip else ""
        print(f"  {describe(decision)}  [{timing}decision {decide_ms:.0f} ms]")

        if decision.action == "followup":
            prompt, turn_no = decision.text, turn_no + 1
        elif decision.action == "next":
            question = controller.next_question(session, question.qid)
            prompt, turn_no, question_start = question.text, 0, now
        else:
            break
    return queue


def load_turn(turn: AnswerTurn, path: Path, offset_ms: int,
              transcribe: Callable[[AudioClip], Transcript]) -> int:
    """Fill the turn's transcript. Returns when the answer ends, on the session timeline."""
    if path.suffix.lower() == ".json":
        t = Transcript.load(path)
        first = t.words[0].start_ms if t.words else 0
        turn.transcript = t.shifted(offset_ms - first)
        return turn.transcript.span.end_ms if t.words else offset_ms
    turn.clip = AudioClip(path, offset_ms)
    turn.transcript = transcribe(turn.clip)
    return turn.clip.span.end_ms


def describe(decision) -> str:
    rule = f" ({decision.rule_id})" if decision.rule_id else ""
    if decision.action == "followup":
        return f"FOLLOW-UP: {decision.text}{rule}"
    step = "NEXT QUESTION" if decision.action == "next" else "END"
    return f"{step}: {decision.reason}{rule}"


def print_plan(session: Session) -> None:
    print(f"PLAN  {session.interview_format}, {session.duration_min} min, "
          f"{len(session.questions)} question(s)")
    for q in session.questions:
        print(f"  {q.qid} [{q.competency}, {q.budget_ms / 60_000:.1f} min] {q.text}\n"
              f"     chosen because {q.reason}")


def print_report(description: dict) -> None:
    print("\nREPORT")
    for q in description["session"]["questions"]:
        if not q["answers"]:
            continue
        print(f"  {q['id']} {q['text']}")
        print("    " + "  ".join(f"{c}: {level}" for c, level in q["ratings"].items()))
        for f in q["feedback"]:
            mark = {"positive": "+", "negative": "-", "note": "*"}[f["polarity"]]
            at = f" @ {clock(f['span']['start_ms'])}" if f["span"] else ""
            print(f"    {mark} {f['text']} ({f['rule_id']}{at})")
            if f["tip"]:
                print(f"        tip: {f['tip']}")
    for p in description["session"]["patterns"]:
        print(f"  * {p['text']} ({p['rule_id']})")


def clock(ms: int) -> str:
    return f"{ms // 60_000}:{ms // 1000 % 60:02d}"


if __name__ == "__main__":
    sys.exit(main())
