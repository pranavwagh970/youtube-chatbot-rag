# YouTube RAG Chat

A full-stack app for asking grounded questions about video transcripts using MiniLM embeddings, FAISS vector search, and Gemini answer generation.

## Architecture

```text
React + Vite frontend
        |
FastAPI backend
        |
YouTube URL or pasted/uploaded transcript
        |
VTT/SRT timestamp parsing -> transcript chunks -> MiniLM embeddings -> FAISS
        |
Gemini answer with source timestamps
```

## Local Setup

### Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

Set `GEMINI_API_KEY` in `backend/.env`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The chat UI can load a YouTube URL, accept pasted transcript text, or upload `.vtt`, `.srt`, and `.txt` files. VTT/SRT timestamps are preserved in source citations; plain-text transcripts are cited by chunk.

The default retriever uses MiniLM embeddings and FAISS semantic search. Set `RETRIEVAL_MODE=keyword` in `backend/.env` only if you need the lighter keyword-search fallback.

## RAG Evaluation

The optional DeepEval suite runs the real retriever and Gemini answerer against an original transcript fixture. It includes a five-question smoke set and a 25-question full set, with answerable and out-of-scope examples. The RAG Triad scores Answer Relevancy, Faithfulness, and Contextual Relevancy; optional Contextual Precision and Contextual Recall score retrieval on answerable questions. A deterministic abstention check covers out-of-scope responses.

From `backend`, install `requirements-eval.txt` and run `python -m evals.run_eval`. See [the evaluation guide](backend/evals/README.md) for full-suite, baseline, and free-tier usage instructions. Evaluation reports stay local and are ignored by Git unless you explicitly save a baseline.

For a no-billing Gemini setup, use a model listed in your Google AI Studio Free tier and keep billing disabled. Free-tier access and rate limits are model- and project-specific; quota errors stop the request and do not trigger a paid fallback. The default model is `gemini-3.5-flash-lite`.

## CI and deterministic checks

GitHub Actions runs backend checks for SRT/VTT/plain-text parsing, YouTube URL parsing, chunk timestamp mapping, and mocked vector retrieval. It also builds the React frontend. These jobs do not call Gemini, YouTube, or any hosted evaluation service.

To run the backend checks locally from `backend`:

```powershell
python -m pip install -r requirements-test.txt
python -m pytest -q tests
```

The evaluation runner remains a separate, manual command because it uses Gemini API requests. See [the evaluation guide](backend/evals/README.md).

## Optional LangSmith tracing

The backend can trace the chat flow, retrieval, and Gemini answer generation in LangSmith. Tracing is off by default. To enable it, set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, and `LANGSMITH_PROJECT` in `backend/.env`. Set `LANGSMITH_ENDPOINT` to match your LangSmith data region; for AWS US use `https://aws.api.smith.langchain.com`, while GCP US uses `https://api.smith.langchain.com`. Traces contain the question, retrieved transcript text, and answer, so enable tracing only for data you are comfortable sending to LangSmith. The API key stays on the backend; CI has no LangSmith credentials and sends no traces.

The frontend expects the API at `http://localhost:8000` by default. To override it, create `frontend/.env`:

```text
VITE_API_BASE_URL=http://localhost:8000
```

## Deployment Shape

- Frontend: Vercel static site
- Backend: Render or Railway web service
- Secret: `GEMINI_API_KEY` only on backend
- Optional persistence: mount backend storage at `INDEX_DIR`

## API

```text
GET  /health
GET  /api/videos
POST /api/videos/load
POST /api/videos/load-transcript
POST /api/chat
```

## Stored Videos

The app saves each indexed transcript under `backend/storage/indexes/<video_id>`. The frontend shows these stored sources so a user can select one and ask questions without loading it again.

Visitor-added videos are saved under `INDEX_DIR`. Add a persistent disk or volume if you want those additional indexes to survive backend restarts in a deployment.

## Preloaded recruiter demo

The backend ships with a compact FAISS index for the public demo video below. At startup, it copies the tracked index into `INDEX_DIR` when that video is not already indexed. The frontend selects it automatically, so a visitor can open the app and start asking questions without entering a URL or uploading a transcript.

```text
https://youtu.be/aircAruvnKk
But what is a neural network? | Deep learning chapter 1
```

The demo index source files are in `backend/demo_data/aircAruvnKk`. Other videos indexed by visitors are saved under `INDEX_DIR` and are not added to the repository.

