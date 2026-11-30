# STARlight

A multimedia expert system for behavioral interview practice (CIS4930, Fall 2026).
It runs a timed mock interview, listens to spoken answers, asks expert-style follow-up
questions, and returns a transcript with timestamped coaching feedback.

- `PLAN.md` — design, decisions, schedule
- `IMPLEMENTATION.md` — step-by-step build order
- `backend/` — Python: shared core, extractors, inference engine, API
- `backend/knowledge/` — the rule base (YAML, editable without code changes)

## Backend setup

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,nlp,speech,api]"
python -m spacy download en_core_web_md
pytest -q          # run the tests
ruff check .       # lint
```

Run a session from files, or start the web API (the first start downloads the Whisper models):
```bash
starlight run --jd tests/fixtures/jd/intern_teamwork.txt --answers my_answer.webm
uvicorn starlight.api.app:app          # http://localhost:8000/docs
```

Validate the knowledge base after editing any YAML file:

```bash
python -c "from starlight.core import KnowledgeBase as K; print(*K.load('knowledge').validate() or ['OK'], sep='\n')"
```

## Web app

Start the API as above, then in a second terminal:

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 (use Chrome)
npm test           # run the tests
```
