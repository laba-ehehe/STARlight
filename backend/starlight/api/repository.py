"""M8 SessionRepository: sessions in SQLite, audio in files.

data/starlight.db
data/sessions/{sid}/{tid}.part{seq}   uploaded chunks (removed after assembly)
data/sessions/{sid}/{tid}.audio       the recording as uploaded (WebM or MP4)
data/sessions/{sid}/{tid}.ogg         seekable copy for replay (Opus only)
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from ..core import AnswerTurn, AudioClip, PlannedQuestion, Session, TextDocument, Transcript

_TABLES = """
CREATE TABLE IF NOT EXISTS sessions (
    sid TEXT PRIMARY KEY, created_at TEXT NOT NULL, format TEXT NOT NULL,
    duration_min INTEGER NOT NULL, jd TEXT NOT NULL, jd_cues TEXT NOT NULL,
    status TEXT NOT NULL, error TEXT, elapsed_ms INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS questions (
    sid TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, pos INTEGER NOT NULL,
    qid TEXT NOT NULL, text TEXT NOT NULL, competency TEXT NOT NULL, budget_ms INTEGER NOT NULL,
    reason TEXT NOT NULL, why TEXT NOT NULL, PRIMARY KEY (sid, qid));
CREATE TABLE IF NOT EXISTS turns (
    sid TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, pos INTEGER NOT NULL,
    tid TEXT NOT NULL, qid TEXT NOT NULL, prompt TEXT NOT NULL, asked_at_ms INTEGER NOT NULL,
    offset_ms INTEGER NOT NULL, path TEXT, transcript TEXT NOT NULL, decision TEXT NOT NULL,
    response TEXT NOT NULL, PRIMARY KEY (sid, tid));
CREATE TABLE IF NOT EXISTS chunks (
    sid TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, tid TEXT NOT NULL,
    seq INTEGER NOT NULL, size INTEGER NOT NULL, PRIMARY KEY (sid, tid, seq));
CREATE TABLE IF NOT EXISTS reports (
    sid TEXT PRIMARY KEY REFERENCES sessions ON DELETE CASCADE,
    json TEXT NOT NULL, xml TEXT NOT NULL);
"""


class SessionRepository:
    def __init__(self, data_dir: str | Path) -> None:
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.db = self.dir / "starlight.db"
        with self._connect() as con:
            con.execute("PRAGMA journal_mode = WAL")
            con.executescript(_TABLES)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """One connection per call: SQLite connections must not cross threads."""
        con = sqlite3.connect(self.db, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        try:
            with con:
                yield con
        finally:
            con.close()

    # ---------------------------------------------------------------- sessions

    def save(self, session: Session, why: dict[str, Any]) -> None:
        """Store a new session with its plan. why: question id → HOW tree."""
        jd = session.job_description
        with self._connect() as con:
            con.execute("INSERT INTO sessions (sid, created_at, format, duration_min, jd, jd_cues,"
                        " status) VALUES (?, ?, ?, ?, ?, ?, 'planned')",
                        (session.id, session.created_at.isoformat(), session.interview_format,
                         session.duration_min, jd.text if jd else "",
                         json.dumps(session.jd_cues)))
            con.executemany("INSERT INTO questions VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
                (session.id, i, q.qid, q.text, q.competency, q.budget_ms, q.reason,
                 json.dumps(why.get(q.qid))) for i, q in enumerate(session.questions)])

    def load(self, sid: str) -> Session:
        """Rebuild the session. Raises KeyError if it does not exist."""
        with self._connect() as con:
            row = self._row(con, sid)
            questions = con.execute("SELECT * FROM questions WHERE sid = ? ORDER BY pos",
                                    (sid,)).fetchall()
            turns = con.execute("SELECT * FROM turns WHERE sid = ? ORDER BY pos",
                                (sid,)).fetchall()
        s = Session(TextDocument(row["jd"]), row["format"], row["duration_min"], session_id=sid)
        s.created_at = datetime.fromisoformat(row["created_at"])
        s.jd_cues = json.loads(row["jd_cues"])
        s.restore_elapsed(row["elapsed_ms"])
        for q in questions:
            s.add_question(PlannedQuestion(q["qid"], q["text"], q["competency"],
                                           q["budget_ms"], q["reason"]))
        for t in turns:
            clip = AudioClip(self.dir / t["path"], t["offset_ms"]) if t["path"] else None
            turn = AnswerTurn(t["tid"], t["qid"], t["prompt"], clip,
                              Transcript.from_dict(json.loads(t["transcript"])), t["asked_at_ms"])
            if clip is not None:
                # Reports carry the replay URL, not a path on this machine.
                turn.extra["audio"] = f"/sessions/{sid}/turns/{t['tid']}/audio"
            s.add_answer(turn)
            s.decisions.append(json.loads(t["decision"]))
        return s

    def why(self, sid: str) -> dict[str, Any]:
        with self._connect() as con:
            rows = con.execute("SELECT qid, why FROM questions WHERE sid = ?", (sid,)).fetchall()
        return {r["qid"]: json.loads(r["why"]) for r in rows}

    def status(self, sid: str) -> tuple[str, str | None]:
        with self._connect() as con:
            row = self._row(con, sid)
        return row["status"], row["error"]

    def set_status(self, sid: str, status: str, error: str | None = None) -> None:
        with self._connect() as con:
            con.execute("UPDATE sessions SET status = ?, error = ? WHERE sid = ?",
                        (status, error, sid))

    def set_elapsed(self, sid: str, elapsed_ms: int) -> None:
        with self._connect() as con:
            con.execute("UPDATE sessions SET elapsed_ms = max(elapsed_ms, ?) WHERE sid = ?",
                        (elapsed_ms, sid))

    def fail_interrupted(self) -> None:
        """At startup: analyses cut off by a restart can be started again with /end."""
        with self._connect() as con:
            con.execute("UPDATE sessions SET status = 'failed', error = "
                        "'the server restarted during the analysis' WHERE status = 'processing'")

    def delete(self, sid: str) -> None:
        """Remove the session, its report and its recordings."""
        with self._connect() as con:
            self._row(con, sid)
            con.execute("DELETE FROM sessions WHERE sid = ?", (sid,))
        shutil.rmtree(self._folder(sid), ignore_errors=True)

    @staticmethod
    def _row(con: sqlite3.Connection, sid: str) -> sqlite3.Row:
        row = con.execute("SELECT * FROM sessions WHERE sid = ?", (sid,)).fetchone()
        if row is None:
            raise KeyError(sid)
        return row

    # ---------------------------------------------------------------- turns

    def save_turn(self, sid: str, turn: AnswerTurn, decision: dict, response: dict) -> None:
        path = str(turn.clip.path.relative_to(self.dir)) if turn.clip else None
        offset = turn.clip.offset_ms if turn.clip else 0
        with self._connect() as con:
            pos = con.execute("SELECT count(*) FROM turns WHERE sid = ?", (sid,)).fetchone()[0]
            con.execute("INSERT INTO turns VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (sid, pos, turn.turn_id, turn.qid, turn.prompt, turn.asked_at_ms, offset,
                         path, json.dumps(turn.transcript.to_dict()), json.dumps(decision),
                         json.dumps(response)))
            con.execute("DELETE FROM chunks WHERE sid = ? AND tid = ?", (sid, turn.turn_id))
        for part in self._folder(sid).glob(f"{turn.turn_id}.part*"):
            part.unlink(missing_ok=True)

    def turn_response(self, sid: str, tid: str) -> dict | None:
        """The stored answer to a finish request, so a retried request repeats it."""
        with self._connect() as con:
            row = con.execute("SELECT response FROM turns WHERE sid = ? AND tid = ?",
                              (sid, tid)).fetchone()
        return json.loads(row["response"]) if row else None

    def audio_path(self, sid: str, tid: str) -> Path | None:
        """The file to replay: the seekable copy if there is one."""
        folder = self._folder(sid)
        return next((p for p in (folder / f"{tid}.ogg", folder / f"{tid}.audio")
                     if p.exists()), None)

    # ---------------------------------------------------------------- audio

    def store_audio(self, sid: str, tid: str, seq: int, data: bytes) -> None:
        """Write one chunk. Sending it again replaces it."""
        folder = self._folder(sid)
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / f"{tid}.tmp{seq}"
        tmp.write_bytes(data)
        tmp.replace(folder / f"{tid}.part{seq}")
        with self._connect() as con:
            con.execute("INSERT OR REPLACE INTO chunks VALUES (?, ?, ?, ?)",
                        (sid, tid, seq, len(data)))

    def missing_chunks(self, sid: str, tid: str, count: int) -> list[int]:
        with self._connect() as con:
            have = {r["seq"] for r in con.execute(
                "SELECT seq FROM chunks WHERE sid = ? AND tid = ?", (sid, tid))}
        return [i for i in range(count) if i not in have]

    def assemble(self, sid: str, tid: str, count: int) -> Path:
        """Join chunks 0..count-1. Later chunks of an abandoned recording are ignored."""
        folder = self._folder(sid)
        dest = folder / f"{tid}.audio"
        with dest.open("wb") as out:
            for seq in range(count):
                out.write((folder / f"{tid}.part{seq}").read_bytes())
        return dest

    def _folder(self, sid: str) -> Path:
        return self.dir / "sessions" / sid

    # ---------------------------------------------------------------- reports

    def save_report(self, sid: str, report: dict, xml: str) -> None:
        with self._connect() as con:
            con.execute("INSERT OR REPLACE INTO reports VALUES (?, ?, ?)",
                        (sid, json.dumps(report), xml))
            con.execute("UPDATE sessions SET status = 'done', error = NULL WHERE sid = ?", (sid,))

    def report(self, sid: str) -> tuple[dict, str] | None:
        with self._connect() as con:
            row = con.execute("SELECT json, xml FROM reports WHERE sid = ?", (sid,)).fetchone()
        return (json.loads(row["json"]), row["xml"]) if row else None
