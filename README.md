# STARlight

A multimedia expert system for behavioral interview practice (CIS4930, Fall 2026).
It plans a timed mock interview from a job description, listens to spoken answers, asks
follow-up questions chosen by rules, and returns a transcript with timestamped coaching
feedback. No large language model takes part in the reasoning: every question, follow-up,
rating and tip comes from a rule you can read in `backend/knowledge/rules.yaml`.

| Where | What |
|---|---|
| `backend/knowledge/` | Rules, fuzzy sets, lexicons, questions (YAML, editable without code) |
| `backend/starlight/core/` | Inference engine: forward and backward chaining, fuzzy strength, HOW and WHY NOT |
| `backend/starlight/` | Job description, planner, speech, content, follow-up, feedback, API |
| `frontend/` | Web app (React, TypeScript) |
| `validation/` | Validation kit: forms, samples, instructions |
| `docs/` | Report draft, demo script, rule table, benchmark |
| `PLAN.md`, `IMPLEMENTATION.md` | Design decisions and build order |

## Install

Needs Python 3.12 and Node 24 or newer. Use Chrome. Developed on macOS (Apple M2).

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,nlp,speech,api]"
python -m spacy download en_core_web_md

cd ../frontend
npm install
```

## Run

Two terminals. The first start downloads the Whisper models (about 550 MB).

```bash
cd backend && source .venv/bin/activate
uvicorn starlight.api.app:app          # add STARLIGHT_WHISPER_DEVICE=mps in front on Apple Silicon
```
```bash
cd frontend
npm run dev                            # http://localhost:5173
```

Without a browser, from audio files or transcripts:

```bash
starlight run --jd tests/fixtures/jd/intern_teamwork.txt --answers my_answer.webm --out report.json
```

| Setting | Default | Meaning |
|---|---|---|
| `STARLIGHT_LIVE_MODEL` | `tiny.en` | Whisper model that feeds the follow-up decision |
| `STARLIGHT_POST_MODEL` | `small.en` | Whisper model for the report; `none` keeps the live transcripts |
| `STARLIGHT_WHISPER_DEVICE` | `cpu` | `cpu`, `mps` (Apple GPU, experimental) or `cuda` |
| `STARLIGHT_DATA` | `backend/data` | Where sessions and recordings are stored |

Recordings never leave the computer. The API has no login and answers only requests
addressed to localhost. "Delete this session" in the report removes the recordings too.

## Test

```bash
cd backend && pytest -q && ruff check .
cd frontend && npm test && npm run build
```

After editing a YAML file in `backend/knowledge/`, check it and log the change in
`backend/knowledge/CHANGELOG.md`:

```bash
python -c "from starlight.core import KnowledgeBase as K; print(*K.load('knowledge').validate() or ['OK'], sep='\n')"
python scripts/rules_table.py          # refresh docs/rules.md
```
