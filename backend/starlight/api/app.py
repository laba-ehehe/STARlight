"""M8 Web API. Run it with:  uvicorn starlight.api.app:app

It is meant for one machine (PLAN D8): it has no login and only answers requests
addressed to localhost.
"""

from __future__ import annotations

import logging
import os
import tempfile
import threading
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import (
    BackgroundTasks,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi import Path as PathParam
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..controller import Prompt, SessionController
from ..core import AnswerTurn, AudioClip, Session, Transcript
from .repository import SessionRepository

log = logging.getLogger("starlight.api")

DATA_DIR = Path(os.environ.get("STARLIGHT_DATA",
                               Path(__file__).resolve().parents[2] / "data"))
MAX_CHUNK = 5 * 1024 * 1024
MAX_PDF = 10 * 1024 * 1024
MAX_JD_CHARS = 50_000
MAX_CHUNKS = 400                     # more than an hour of 10 s chunks
WEB_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]

Transcribe = Callable[[AudioClip], Transcript]
# Strict ids: they become file names.
Sid = Annotated[str, PathParam(pattern=r"^[0-9a-f]{12}$")]
Tid = Annotated[str, PathParam(pattern=r"^q[0-9]{1,2}\.[0-9]$")]


class FinishTurn(BaseModel):
    """Times are on the session timeline, which the browser keeps (pauses excluded)."""

    chunks: int = Field(ge=0, le=MAX_CHUNKS)          # 0 = the question was skipped
    asked_at_ms: int = Field(ge=0)
    offset_ms: int = Field(ge=0)                      # when the recording started
    question_elapsed_ms: int = Field(ge=0)
    session_elapsed_ms: int = Field(ge=0)


class EndSession(BaseModel):
    session_elapsed_ms: int = Field(default=0, ge=0)


class Services:
    """Everything slow to load, loaded once."""

    def __init__(self, controller: SessionController, live: Transcribe,
                 post: Callable[[], Transcribe | None]) -> None:
        self.controller = controller
        self.live = live
        self.post = post                   # called when the first report needs it
        self.whisper = threading.Lock()    # one transcription at a time
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def lock(self, sid: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(sid, threading.Lock())

    @classmethod
    def load(cls) -> Services:
        from ..speech.transcriber import POST_MODEL, SpeechTranscriber

        live = SpeechTranscriber.live().transcribe

        def post() -> Transcribe | None:
            # STARLIGHT_POST_MODEL=none keeps the live transcripts (faster reports).
            return None if POST_MODEL == "none" else SpeechTranscriber.post_session().transcribe

        return cls(SessionController.load(), live, post)


def create_app(services: Services | None = None, data_dir: str | Path = DATA_DIR) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.repo = SessionRepository(data_dir)
        app.state.repo.fail_interrupted()
        app.state.services = services or await run_in_threadpool(Services.load)
        yield

    app = FastAPI(title="STARlight", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=WEB_ORIGINS,
                       allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["*"])
    app.add_middleware(TrustedHostMiddleware,
                       allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    def repo() -> SessionRepository:
        return app.state.repo

    def svc() -> Services:
        return app.state.services

    def load(sid: str) -> Session:
        try:
            return repo().load(sid)
        except KeyError:
            raise HTTPException(404, "no such session") from None

    # ------------------------------------------------------------ sessions

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/sessions", status_code=201)
    def create_session(interview_format: Annotated[str, Form(alias="format")],
                       duration_min: Annotated[int, Form()],
                       jd_text: Annotated[str, Form(max_length=MAX_JD_CHARS)] = "",
                       role: Annotated[str, Form(max_length=100)] = "",
                       company: Annotated[str, Form(max_length=100)] = "",
                       jd_file: Annotated[UploadFile | None, File()] = None) -> dict:
        text = _read_jd(jd_file, svc().controller) if jd_file is not None else jd_text
        if not text.strip():
            raise HTTPException(422, "The job description has no text. A scanned PDF cannot be "
                                     "read; paste the text instead.")
        try:
            session, plan = svc().controller.create_session(
                text[:MAX_JD_CHARS], interview_format, duration_min,
                role=role.strip(), company=company.strip())
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        repo().save(session, {q.qid: plan.why(q.qid) for q in session.questions})
        return describe(session)

    def describe(session: Session) -> dict:
        status, error = repo().status(session.id)
        why = repo().why(session.id)
        prompt = svc().controller.current_prompt(session)
        return {
            "id": session.id, "format": session.interview_format,
            "duration_min": session.duration_min, "status": status, "error": error,
            "elapsed_ms": session.elapsed_ms(), "cues": session.jd_cues,
            "questions": [{**q.to_dict(), "why": why.get(q.qid)} for q in session.questions],
            "answered": [t.turn_id for t in session.answers],
            "prompt": prompt.to_dict() if prompt else None,
        }

    @app.get("/sessions/{sid}")
    def get_session(sid: Sid) -> dict:
        return describe(load(sid))

    @app.delete("/sessions/{sid}", status_code=204)
    def delete_session(sid: Sid) -> None:
        with svc().lock(sid):
            load(sid)
            if repo().status(sid)[0] == "processing":
                raise HTTPException(409, "the report is being prepared; try again later")
            repo().delete(sid)

    # ------------------------------------------------------------ live

    @app.put("/sessions/{sid}/turns/{tid}/chunks/{seq}", status_code=204)
    async def put_chunk(sid: Sid, tid: Tid, request: Request,
                        seq: Annotated[int, PathParam(ge=0, lt=MAX_CHUNKS)]) -> None:
        data = bytearray()
        async for part in request.stream():
            data += part
            if len(data) > MAX_CHUNK:
                raise HTTPException(413, "chunk too large")
        await run_in_threadpool(store_chunk, sid, tid, seq, bytes(data))

    def store_chunk(sid: str, tid: str, seq: int, data: bytes) -> None:
        with svc().lock(sid):
            session = load(sid)
            if repo().turn_response(sid, tid) is not None:
                return                       # a late retry of a finished turn
            _expect_live(sid)
            _expect_turn(session, tid)
            repo().store_audio(sid, tid, seq, data)

    def _expect_live(sid: str) -> None:
        if repo().status(sid)[0] not in {"planned", "live"}:
            raise HTTPException(409, "the session has ended")

    def _expect_turn(session: Session, tid: str) -> Prompt:
        prompt = svc().controller.current_prompt(session)
        if prompt is None or prompt.turn_id != tid:
            expected = prompt.turn_id if prompt else "none, the session is over"
            raise HTTPException(409, f"unexpected turn {tid} (expected {expected})")
        return prompt

    @app.post("/sessions/{sid}/turns/{tid}/finish")
    def finish_turn(sid: Sid, tid: Tid, body: FinishTurn) -> dict:
        with svc().lock(sid):
            session = load(sid)
            done = repo().turn_response(sid, tid)
            if done is not None:
                return done
            _expect_live(sid)
            prompt = _expect_turn(session, tid)
            started = time.perf_counter()
            turn = AnswerTurn(tid, prompt.qid, prompt.text, asked_at_ms=body.asked_at_ms)
            turn.clip, turn.transcript = _record(sid, tid, body)
            transcribed = time.perf_counter()
            decision = svc().controller.finish_turn(
                session, turn, question_elapsed_ms=body.question_elapsed_ms,
                time_left_ms=max(0, session.duration_ms - body.session_elapsed_ms))
            following = svc().controller.current_prompt(session)
            now = time.perf_counter()
            response = {
                "action": decision.action, "reason": decision.reason, "text": decision.text,
                "rule_id": decision.rule_id, "transcript": turn.transcript.text,
                "transcribe_ms": round((transcribed - started) * 1000),
                "decision_ms": round((now - started) * 1000),
                "prompt": following.to_dict() if following else None,
            }
            repo().save_turn(sid, turn, session.decisions[-1], response)
            repo().set_elapsed(sid, body.session_elapsed_ms)
            repo().set_status(sid, "live")
            return response

    def _record(sid: str, tid: str, body: FinishTurn) -> tuple[AudioClip | None, Transcript]:
        """Assemble, transcribe and make the replay copy. No chunks: an empty answer."""
        if body.chunks == 0:
            return None, Transcript([])
        if missing := repo().missing_chunks(sid, tid, body.chunks):
            raise HTTPException(409, {"message": "chunks are missing", "missing": missing})
        path = repo().assemble(sid, tid, body.chunks)
        clip = AudioClip(path, body.offset_ms)
        try:
            with svc().whisper:
                transcript = svc().live(clip)
        except Exception:
            log.exception("could not transcribe %s %s", sid, tid)
            raise HTTPException(422, "The recording could not be read. "
                                     "Please record the answer again.") from None
        transcript.meta.pop("source", None)            # a path on this machine
        try:
            clip.remux(path.with_suffix(".ogg"))
        except Exception as e:  # noqa: BLE001 — replay falls back to the original file
            log.warning("no seekable copy of %s %s: %s", sid, tid, e)
            path.with_suffix(".ogg").unlink(missing_ok=True)
        clip.close()
        return clip, transcript

    # ------------------------------------------------------------ after the session

    @app.post("/sessions/{sid}/end", status_code=202)
    def end_session(sid: Sid, background: BackgroundTasks, body: EndSession | None = None) -> dict:
        with svc().lock(sid):
            session = load(sid)
            status, _ = repo().status(sid)
            if status in {"processing", "done"}:
                return {"status": status}
            if not session.answers:
                raise HTTPException(409, "nothing was answered")
            if body:
                repo().set_elapsed(sid, body.session_elapsed_ms)
            repo().set_status(sid, "processing")
        background.add_task(analyze, sid)
        return {"status": "processing"}

    def analyze(sid: str) -> None:
        try:
            session = repo().load(sid)
            report = svc().controller.report(session, post_transcriber())
            repo().save_report(sid, report.to_json(), report.to_xml())
        except Exception as e:
            log.exception("analysis of %s failed", sid)
            repo().set_status(sid, "failed", f"{type(e).__name__}: {e}")

    def post_transcriber() -> Transcribe | None:
        better = svc().post()
        if better is None:
            return None

        def transcribe(clip: AudioClip) -> Transcript:
            with svc().whisper:
                transcript = better(clip)
            transcript.meta.pop("source", None)
            clip.close()
            return transcript
        return transcribe

    @app.get("/sessions/{sid}/report")
    def get_report(sid: Sid) -> Response:
        load(sid)
        found = repo().report(sid)
        if found:
            return JSONResponse(found[0])
        status, error = repo().status(sid)
        if status == "processing":
            return JSONResponse({"status": status}, 202)
        if status == "failed":
            return JSONResponse({"status": status, "error": error}, 500)
        raise HTTPException(409, "the session has not ended")

    @app.get("/sessions/{sid}/description.json")
    def description_json(sid: Sid) -> Response:
        return JSONResponse(_report(sid)[0], headers=_download(sid, "json"))

    @app.get("/sessions/{sid}/description.xml")
    def description_xml(sid: Sid) -> Response:
        return Response(_report(sid)[1], media_type="application/xml",
                        headers=_download(sid, "xml"))

    def _report(sid: str) -> tuple[dict, str]:
        load(sid)
        found = repo().report(sid)
        if found is None:
            raise HTTPException(409, "the report is not ready")
        return found

    @app.get("/sessions/{sid}/turns/{tid}/audio")
    def turn_audio(sid: Sid, tid: Tid) -> FileResponse:
        load(sid)
        path = repo().audio_path(sid, tid)
        if path is None:
            raise HTTPException(404, "no recording")
        return FileResponse(path, media_type=_media_type(path))

    return app


def _read_jd(upload: UploadFile, controller: SessionController) -> str:
    data = upload.file.read(MAX_PDF + 1)
    if len(data) > MAX_PDF:
        raise HTTPException(413, "the file is larger than 10 MB")
    if not data.startswith(b"%PDF"):
        return data.decode("utf-8", errors="replace")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "jd.pdf"
        path.write_bytes(data)
        try:
            return controller.jd.parse(path).text
        except Exception:
            log.exception("could not read the uploaded PDF")
            raise HTTPException(422, "The PDF could not be read. "
                                     "Paste the text instead.") from None


def _media_type(path: Path) -> str:
    if path.suffix == ".ogg":
        return "audio/ogg"
    with path.open("rb") as f:
        head = f.read(12)
    return "audio/mp4" if head[4:8] == b"ftyp" else "audio/webm"


def _download(sid: str, kind: str) -> dict[str, Any]:
    return {"Content-Disposition": f'attachment; filename="starlight-{sid}.{kind}"'}


app = create_app()
