"""SessionController and the CLI: job description → plan → answers → report."""

import json
import xml.etree.ElementTree as ET

import jsonschema
import pytest
from helpers import FIXTURES, spoken

from starlight import cli
from starlight.controller import SessionController
from starlight.core import AnswerTurn, Transcript
from starlight.feedback.report import schema

JD = FIXTURES / "jd" / "intern_teamwork.txt"
TRANSCRIPTS = FIXTURES / "transcripts"
RESULT = "In the end, we won second place out of forty teams."


@pytest.fixture
def controller(kb, nlp, monkeypatch):
    c = SessionController(kb, nlp)
    monkeypatch.setattr(SessionController, "load", classmethod(lambda cls: c))
    return c


@pytest.fixture
def follow_up(tmp_path):
    path = tmp_path / "follow.json"
    spoken(RESULT).write(path)
    return path


def run(capsys, *args):
    code = cli.main(["run", "--jd", str(JD), *map(str, args)])
    return code, capsys.readouterr()


# ---------------------------------------------------------------- controller


def test_controller_session(controller):
    session, plan = controller.create_session(JD, "phone", 15)
    assert [q.competency for q in session.questions] == ["teamwork"] and plan.why("q1")
    text = session.questions[0].text
    first = AnswerTurn("q1.0", "q1", text,
                       transcript=Transcript.load(TRANSCRIPTS / "no_result.json"))
    d = controller.finish_turn(session, first, question_elapsed_ms=75_000,
                               time_left_ms=700_000)
    assert (d.action, d.rule_id) == ("followup", "R7")
    second = AnswerTurn("q1.1", "q1", d.text, transcript=spoken(RESULT, offset_ms=90_000))
    d = controller.finish_turn(session, second, question_elapsed_ms=95_000,
                               time_left_ms=680_000)
    assert (d.action, d.reason) == ("end", "cap-reached")
    described = controller.report(session).to_json()["session"]
    jsonschema.validate({"session": described}, schema())
    assert described["job_description"]["cues"][0]["competency"] == "teamwork"
    assert [x["action"] for x in described["questions"][0]["followup_decisions"]] == [
        "followup", "end"]


def test_same_follow_up_is_not_asked_twice(controller):
    session, _ = controller.create_session(JD, "panel", 30)
    q = session.questions[0]
    t = Transcript.load(TRANSCRIPTS / "no_result.json")
    d = controller.finish_turn(session, AnswerTurn("q1.0", "q1", q.text, transcript=t),
                               question_elapsed_ms=75_000, time_left_ms=1_700_000)
    assert d.rule_id == "R7"
    vague = spoken("It was a lot of work for the group.", offset_ms=90_000)
    d = controller.finish_turn(session, AnswerTurn("q1.1", "q1", d.text, transcript=vague),
                               question_elapsed_ms=95_000, time_left_ms=1_680_000)
    assert (d.action, d.reason) == ("next", "already-asked")


# ---------------------------------------------------------------- CLI


def test_plan_only(controller, capsys):
    code, out = run(capsys, "--format", "panel", "--duration", "30")
    assert code == 0 and "PLAN  panel, 30 min, 4 question(s)" in out.out
    assert "chosen because R2: the job description mentions 'team'" in out.out
    assert "REPORT" not in out.out


@pytest.mark.parametrize(("name", "line"), [
    ("no_result", "FOLLOW-UP: What was the outcome? (R7)"),
    ("we_heavy", "FOLLOW-UP: What did you personally do? (R6)"),
    ("strong", "END: complete"),
])
def test_decision_line(controller, capsys, name, line):
    code, out = run(capsys, "--answers", TRANSCRIPTS / f"{name}.json")
    assert code == 0 and line in out.out and "REPORT" in out.out


def test_follow_up_answer_and_exports(controller, capsys, tmp_path, follow_up):
    report, xml = tmp_path / "r.json", tmp_path / "r.xml"
    code, out = run(capsys, "--answers", TRANSCRIPTS / "no_result.json", follow_up,
                    TRANSCRIPTS / "strong.json", "--out", report, "--xml", xml, "--facts")
    assert code == 0
    assert "[q1.1] What was the outcome?" in out.out and "END: cap-reached (R28)" in out.out
    assert "(STAR-SEGMENT q1 result" in out.out                       # --facts
    assert "not used, the session had ended: strong.json" in out.out
    d = json.loads(report.read_text())
    jsonschema.validate(d, schema())
    [q] = d["session"]["questions"]
    assert "R7" not in {f["rule_id"] for f in q["feedback"]}          # the follow-up fixed it
    turns = [a["span"] for a in q["answers"]]
    assert turns[0]["end_ms"] < turns[1]["start_ms"]                  # one session timeline
    assert ET.parse(xml).getroot().tag == "SessionDescription"


def test_several_questions(controller, capsys):
    strong = TRANSCRIPTS / "strong.json"
    code, out = run(capsys, "--format", "video", "--duration", "20", "--answers", strong, strong)
    assert code == 0 and "[q1.0]" in out.out and "[q2.0]" in out.out
    assert "NEXT QUESTION: cap-reached (R28)" in out.out and "END: cap-reached" in out.out


@pytest.mark.parametrize("args", [["--answers", "missing.webm"], ["--duration", "5"]])
def test_bad_input_is_one_clear_line(controller, capsys, args):
    code, out = run(capsys, *args)
    assert code == 2 and out.err.startswith("starlight: ") and "Traceback" not in out.err
