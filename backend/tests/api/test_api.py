"""M8 web API: create → upload → finish → end → report, with a scripted transcriber."""

import sqlite3
import xml.etree.ElementTree as ET

import jsonschema
import pytest
from fastapi.testclient import TestClient
from helpers import FIXTURES, spoken

from starlight.api.app import Services, create_app
from starlight.api.repository import SessionRepository
from starlight.controller import SessionController
from starlight.core import Transcript
from starlight.feedback.report import schema

AUDIO = (FIXTURES / "audio" / "synthetic" / "short_answer.webm").read_bytes()
JD = "Software intern. Work closely with a cross-functional team."
RESULT = "In the end, we won second place out of forty teams."


def words(name):
    return " ".join(w.text for w in Transcript.load(FIXTURES / f"transcripts/{name}.json").words)


class Script:
    """Stands in for Whisper: says the next scripted answer at the clip's offset."""

    def __init__(self):
        self.lines = []
        self.error = None
        self.calls = 0

    def __call__(self, clip):
        self.calls += 1
        if self.error:
            raise self.error
        assert clip.duration_ms() > 0                      # the assembled file decodes
        t = spoken(self.lines.pop(0), offset_ms=clip.offset_ms)
        t.meta["source"] = str(clip.path)
        return t


@pytest.fixture
def script():
    return Script()


@pytest.fixture
def make_client(kb, nlp, script, tmp_path):
    controller = SessionController(kb, nlp)

    def make(post=None):
        app = create_app(Services(controller, script, lambda: post), tmp_path)
        return TestClient(app)
    return make


@pytest.fixture
def client(make_client):
    with make_client() as c:
        yield c


def create(client, fmt="phone", minutes=15, **data):
    r = client.post("/sessions", data={"format": fmt, "duration_min": minutes,
                                       "jd_text": JD, **data})
    assert r.status_code == 201, r.text
    return r.json()


def upload(client, sid, tid, data=AUDIO, size=20_000):
    parts = [data[i:i + size] for i in range(0, len(data), size)]
    for seq, part in enumerate(parts):
        r = client.put(f"/sessions/{sid}/turns/{tid}/chunks/{seq}", content=part)
        assert r.status_code == 204, r.text
    return len(parts)


def finish(client, sid, tid, chunks, offset=2_000, elapsed=75_000):
    return client.post(f"/sessions/{sid}/turns/{tid}/finish", json={
        "chunks": chunks, "asked_at_ms": max(0, offset - 2_000), "offset_ms": offset,
        "question_elapsed_ms": elapsed, "session_elapsed_ms": elapsed})


def answer(client, sid, tid, **kw):
    r = finish(client, sid, tid, upload(client, sid, tid), **kw)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- whole cycle


def test_full_cycle(client, script):
    script.lines = [words("no_result"), RESULT]
    s = create(client)
    sid = s["id"]
    assert s["status"] == "planned" and s["prompt"]["turn_id"] == "q1.0"
    assert s["questions"][0]["why"]["rule"] == "R2"

    d = answer(client, sid, "q1.0")
    assert (d["action"], d["rule_id"], d["text"]) == ("followup", "R7", "What was the outcome?")
    assert d["prompt"] == {"turn_id": "q1.1", "qid": "q1", "followup": True,
                           "text": "What was the outcome?"}
    d = answer(client, sid, "q1.1", offset=90_000, elapsed=100_000)
    assert (d["action"], d["prompt"]) == ("end", None)
    assert client.get(f"/sessions/{sid}").json()["status"] == "live"

    assert client.get(f"/sessions/{sid}/report").status_code == 409       # not ended yet
    r = client.post(f"/sessions/{sid}/end", json={"session_elapsed_ms": 105_000})
    assert r.status_code == 202
    r = client.get(f"/sessions/{sid}/report")                             # background task ran
    assert r.status_code == 200
    report = r.json()
    jsonschema.validate(report, schema())
    described = report["session"]
    assert described["elapsed_ms"] == 105_000 and described["id"] == sid
    [q] = described["questions"]
    assert [a["turn"] for a in q["answers"]] == ["q1.0", "q1.1"]
    assert q["answers"][1]["span"]["start_ms"] == 90_000
    assert q["answers"][0]["audio"] == f"/sessions/{sid}/turns/q1.0/audio"
    assert [x["action"] for x in q["followup_decisions"]] == ["followup", "end"]
    assert "R7" not in {f["rule_id"] for f in q["feedback"]}

    assert client.get(f"/sessions/{sid}/description.json").json() == report
    xml = client.get(f"/sessions/{sid}/description.xml")
    assert "attachment" in xml.headers["content-disposition"]
    assert ET.fromstring(xml.text).tag == "SessionDescription"


def test_no_local_paths_leak(client, script, tmp_path):
    script.lines = [words("strong")]
    sid = create(client)["id"]
    answer(client, sid, "q1.0")
    client.post(f"/sessions/{sid}/end")
    for path in ("report", "description.xml"):
        assert str(tmp_path) not in client.get(f"/sessions/{sid}/{path}").text


def test_audio_is_seekable_ogg_with_ranges(client, script):
    script.lines = [words("strong")]
    sid = create(client)["id"]
    answer(client, sid, "q1.0")
    url = f"/sessions/{sid}/turns/q1.0/audio"
    r = client.get(url)
    assert r.headers["content-type"] == "audio/ogg" and r.content[:4] == b"OggS"
    part = client.get(url, headers={"Range": "bytes=100-199"})
    assert part.status_code == 206 and part.content == r.content[100:200]


def test_report_uses_the_post_session_transcripts(make_client, script):
    script.lines = [words("no_result")]
    with make_client(post=lambda clip: spoken(words("strong"), clip.offset_ms)) as client:
        sid = create(client)["id"]
        assert answer(client, sid, "q1.0")["rule_id"] == "R7"
        client.post(f"/sessions/{sid}/end")
        [q] = client.get(f"/sessions/{sid}/report").json()["session"]["questions"]
    assert set(q["ratings"].values()) == {"strong"}
    assert q["followup_decisions"][0]["rule_id"] == "R7"          # what really happened


# ---------------------------------------------------------------- uploads and retries


def test_resent_chunk_is_not_duplicated(client, script, tmp_path):
    script.lines = [words("strong")]
    sid = create(client)["id"]
    n = upload(client, sid, "q1.0")
    upload(client, sid, "q1.0")
    assert finish(client, sid, "q1.0", n).status_code == 200
    assert (tmp_path / "sessions" / sid / "q1.0.audio").read_bytes() == AUDIO
    assert not list((tmp_path / "sessions" / sid).glob("*.part*"))


def test_missing_chunk_is_reported_and_can_be_sent(client, script):
    script.lines = [words("strong")]
    sid = create(client)["id"]
    n = upload(client, sid, "q1.0")
    r = finish(client, sid, "q1.0", n + 1)
    assert r.status_code == 409 and r.json()["detail"]["missing"] == [n]
    assert finish(client, sid, "q1.0", n).status_code == 200


def test_retried_finish_returns_the_same_decision(client, script):
    script.lines = [words("no_result")]
    sid = create(client)["id"]
    n = upload(client, sid, "q1.0")
    first, again = finish(client, sid, "q1.0", n), finish(client, sid, "q1.0", n)
    assert first.json() == again.json() and script.calls == 1


def test_unreadable_recording_can_be_recorded_again(client, script):
    sid = create(client)["id"]
    script.error = RuntimeError("decode failed")
    r = finish(client, sid, "q1.0", upload(client, sid, "q1.0"))
    assert r.status_code == 422 and "again" in r.json()["detail"]
    script.error, script.lines = None, [words("strong")]
    assert answer(client, sid, "q1.0")["reason"] == "complete"


def test_skipped_question_asks_the_bare_answer_follow_up(client):
    sid = create(client)["id"]
    d = finish(client, sid, "q1.0", 0, elapsed=5_000).json()
    assert (d["action"], d["rule_id"], d["transcript"]) == ("followup", "R30", "")
    assert client.get(f"/sessions/{sid}/turns/q1.0/audio").status_code == 404


def test_turns_must_come_in_order(client, script):
    sid = create(client)["id"]
    assert finish(client, sid, "q2.0", 0).status_code == 409
    assert client.put(f"/sessions/{sid}/turns/q1.1/chunks/0", content=b"x").status_code == 409
    script.lines = [words("strong")]
    answer(client, sid, "q1.0")
    assert finish(client, sid, "q1.1", 0).status_code == 409      # the session is over


@pytest.mark.parametrize("path", [
    "/sessions/..%2F..%2Fetc/report", "/sessions/ABCDEF123456", "/sessions/123456789abc/report/x",
    "/sessions/123456789abc/turns/..%2Fx/audio", "/sessions/123456789abc/turns/q1.x/audio"])
def test_odd_ids_are_rejected(client, path):
    assert client.get(path).status_code in {404, 422}


def test_limits(client):
    sid = create(client)["id"]
    url = f"/sessions/{sid}/turns/q1.0/chunks"
    assert client.put(f"{url}/0", content=b"x" * (5 * 1024 * 1024 + 1)).status_code == 413
    assert client.put(f"{url}/400", content=b"x").status_code == 422
    assert client.get("/health", headers={"Host": "evil.example"}).status_code == 400


# ---------------------------------------------------------------- setup


@pytest.mark.parametrize("data", [
    {"format": "chat"}, {"duration_min": 5}, {"duration_min": 90}, {"jd_text": "  "}])
def test_bad_setup(client, data):
    r = client.post("/sessions", data={"format": "phone", "duration_min": 15,
                                       "jd_text": JD, **data})
    assert r.status_code == 422


def test_job_description_files(client):
    form = {"format": "phone", "duration_min": 15}
    r = client.post("/sessions", data=form, files={"jd_file": ("jd.txt", JD.encode())})
    assert r.status_code == 201 and r.json()["cues"]
    r = client.post("/sessions", data=form, files={"jd_file": ("jd.pdf", b"%PDF-broken")})
    assert r.status_code == 422 and "PDF" in r.json()["detail"]


# ---------------------------------------------------------------- storage


def test_session_survives_a_restart(make_client, script):
    script.lines = [words("no_result"), RESULT]
    with make_client() as client:
        sid = create(client)["id"]
        answer(client, sid, "q1.0")
    with make_client() as client:
        s = client.get(f"/sessions/{sid}").json()
        assert s["answered"] == ["q1.0"] and s["prompt"]["text"] == "What was the outcome?"
        assert s["elapsed_ms"] == 75_000
        assert answer(client, sid, "q1.1", offset=90_000)["action"] == "end"


def test_interrupted_analysis_can_be_restarted(make_client, script, tmp_path):
    script.lines = [words("strong")]
    with make_client() as client:
        sid = create(client)["id"]
        answer(client, sid, "q1.0")
        SessionRepository(tmp_path).set_status(sid, "processing")
        assert client.get(f"/sessions/{sid}/report").status_code == 202
    with make_client() as client:
        assert client.get(f"/sessions/{sid}/report").status_code == 500
        client.post(f"/sessions/{sid}/end")
        assert client.get(f"/sessions/{sid}/report").status_code == 200


def test_failed_analysis_is_reported(make_client, script):
    def broken(clip):
        raise RuntimeError("no model")

    script.lines = [words("strong")]
    with make_client(post=broken) as client:
        sid = create(client)["id"]
        answer(client, sid, "q1.0")
        client.post(f"/sessions/{sid}/end")
        r = client.get(f"/sessions/{sid}/report")
    assert r.status_code == 500 and "no model" in r.json()["error"]


def test_end_rules(client, script):
    sid = create(client)["id"]
    assert client.post(f"/sessions/{sid}/end").status_code == 409        # nothing answered
    script.lines = [words("no_result")]
    answer(client, sid, "q1.0")
    assert client.post(f"/sessions/{sid}/end").json() == {"status": "processing"}
    assert client.post(f"/sessions/{sid}/end").json() == {"status": "done"}
    assert finish(client, sid, "q1.1", 0).status_code == 409             # ended early


def test_delete_removes_recordings_and_rows(client, script, tmp_path):
    script.lines = [words("strong")]
    sid = create(client)["id"]
    answer(client, sid, "q1.0")
    client.post(f"/sessions/{sid}/end")
    assert client.delete(f"/sessions/{sid}").status_code == 204
    assert client.get(f"/sessions/{sid}").status_code == 404
    assert not (tmp_path / "sessions" / sid).exists()
    con = sqlite3.connect(tmp_path / "starlight.db")
    for table in ("sessions", "questions", "turns", "chunks", "reports"):
        assert con.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
    con.close()
