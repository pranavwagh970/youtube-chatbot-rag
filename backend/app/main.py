import hashlib
import logging
import shutil
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langsmith import traceable

from app.config import get_settings
from app.llm import GeminiAnswerer
from app.rag_pipeline import RAGPipeline, RetrievedChunk
from app.schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    LoadVideoRequest,
    LoadTranscriptRequest,
    SourceChunk,
    StoredVideo,
    StoredVideosResponse,
    VideoLoadResponse,
)
from app.storage import IndexStorage
from app.tracing import configure_langsmith
from app.time_utils import format_range
from app.transcript_parser import parse_transcript
from app.youtube_loader import extract_video_id, fetch_transcript
from app.youtube_loader import fetch_video_title

settings = get_settings()
if configure_langsmith(settings):
    logging.getLogger(__name__).info("LangSmith tracing is enabled for project %s.", settings.langsmith_project)
elif settings.langsmith_tracing:
    logging.getLogger(__name__).warning("LangSmith tracing was requested but no API key is configured; tracing is disabled.")
storage = IndexStorage(settings.index_dir)
DEMO_VIDEO_ID = "aircAruvnKk"


def seed_demo_index() -> None:
    """Copy the tracked demo index into runtime storage when it is not present."""
    if storage.exists(DEMO_VIDEO_ID):
        return

    source_dir = Path(__file__).resolve().parents[1] / "demo_data" / DEMO_VIDEO_ID
    required_files = ("index.faiss", "chunks.json", "metadata.json")
    missing_files = [name for name in required_files if not (source_dir / name).is_file()]
    if missing_files:
        raise FileNotFoundError(
            f"Preloaded demo index is incomplete; missing {', '.join(missing_files)} in {source_dir}."
        )

    destination_dir = storage.video_dir(DEMO_VIDEO_ID)
    destination_dir.mkdir(parents=True, exist_ok=True)
    for name in required_files:
        shutil.copy2(source_dir / name, destination_dir / name)
    logging.getLogger(__name__).info("Preloaded demo video %s into %s.", DEMO_VIDEO_ID, destination_dir)


seed_demo_index()
rag = RAGPipeline(settings=settings, storage=storage)
answerer = GeminiAnswerer(settings=settings)

app = FastAPI(
    title="YouTube RAG Chat API",
    version="0.1.0",
)

allowed_origins = {
    settings.frontend_origin,
    "http://localhost:5173",
    "http://127.0.0.1:5173",
}

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(allowed_origins),
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "YouTube RAG Chat API",
        "docs": "/docs",
    }


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/api/videos", response_model=StoredVideosResponse)
def list_videos() -> StoredVideosResponse:
    videos: list[StoredVideo] = []
    for video in storage.list_videos():
        video_id = str(video["video_id"])
        title = str(video["title"])
        metadata = storage.read_metadata(video_id)
        if title == video_id and metadata.get("source_type", "youtube") == "youtube":
            title = fetch_video_title(video_id)
            storage.save_metadata(
                video_id=video_id,
                title=title,
                source_type=str(metadata.get("source_type", "youtube")),
                has_timestamps=bool(metadata.get("has_timestamps", True)),
            )

        videos.append(
            StoredVideo(
                video_id=video_id,
                title=title,
                chunks=int(video["chunks"]),
                source_type=str(video["source_type"]),
                has_timestamps=bool(video["has_timestamps"]),
            )
        )
    return StoredVideosResponse(videos=videos)


@app.post("/api/videos/load", response_model=VideoLoadResponse)
def load_video(payload: LoadVideoRequest) -> VideoLoadResponse:
    try:
        video_id = extract_video_id(payload.youtube_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if rag.has_index(video_id) and not payload.force_refresh:
        video_index = rag.get_index(video_id)
        metadata = storage.read_metadata(video_id)
        return VideoLoadResponse(
            video_id=video_id,
            title=metadata["title"],
            chunks=len(video_index.chunks),
            cached=True,
            message="Video is ready to chat.",
            source_type=str(metadata.get("source_type", "youtube")),
            has_timestamps=bool(metadata.get("has_timestamps", True)),
        )

    try:
        title = fetch_video_title(video_id)
        segments = fetch_transcript(video_id, language=payload.language)
        video_index = rag.build_index(video_id, segments, title)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not load video: {exc}") from exc

    return VideoLoadResponse(
        video_id=video_id,
        title=title,
        chunks=len(video_index.chunks),
        cached=False,
        message="Video indexed successfully.",
        source_type="youtube",
        has_timestamps=True,
    )


@app.post("/api/videos/load-transcript", response_model=VideoLoadResponse)
def load_transcript(payload: LoadTranscriptRequest) -> VideoLoadResponse:
    transcript = payload.transcript.strip()
    title = payload.title.strip() or "Imported transcript"
    if not transcript:
        raise HTTPException(status_code=400, detail="Transcript cannot be empty.")

    try:
        segments, has_timestamps = parse_transcript(
            transcript,
            transcript_format=payload.transcript_format,
        )
        digest = hashlib.sha256(transcript.encode("utf-8")).hexdigest()[:16]
        video_id = f"transcript-{digest}"
        video_index = rag.build_index(
            video_id,
            segments,
            title,
            source_type=payload.input_method,
            has_timestamps=has_timestamps,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not index transcript: {exc}") from exc

    return VideoLoadResponse(
        video_id=video_id,
        title=title,
        chunks=len(video_index.chunks),
        cached=False,
        message="Transcript indexed successfully.",
        source_type=payload.input_method,
        has_timestamps=has_timestamps,
    )


@traceable(name="youtube_rag_chat", run_type="chain")
def run_rag_turn(video_id: str, question: str, top_k: int) -> tuple[str, list[RetrievedChunk]]:
    retrieved = rag.retrieve(video_id, question, top_k)
    answer = answerer.answer(question, retrieved)
    return answer, retrieved


@app.post("/api/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    try:
        answer, retrieved = run_rag_turn(payload.video_id, question, payload.top_k)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        error_text = str(exc).lower()
        if "429" in error_text or "resource_exhausted" in error_text or "quota" in error_text:
            raise HTTPException(
                status_code=429,
                detail=(
                    "Gemini's free-tier quota or rate limit was reached. Check the active model limit in AI Studio and retry after it resets."
                ),
            ) from exc
        if "403" in error_text or "permission_denied" in error_text:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Gemini rejected this request. Check that the API key is valid and the configured model is available to this AI Studio project."
                ),
            ) from exc
        if "404" in error_text or "not_found" in error_text:
            raise HTTPException(
                status_code=503,
                detail=(
                    "The configured Gemini model was not found. Set GEMINI_MODEL to a model available to your AI Studio project."
                ),
            ) from exc
        if "503" in error_text or "unavailable" in error_text:
            raise HTTPException(
                status_code=503,
                detail="Gemini is temporarily unavailable. Please retry later.",
            ) from exc
        raise HTTPException(status_code=500, detail=f"Could not answer question: {exc}") from exc

    metadata = storage.read_metadata(payload.video_id)
    sources = []
    for item in retrieved:
        chunk = item.chunk
        if chunk.start is None or chunk.end is None:
            timestamp = f"Transcript chunk {chunk.chunk_id + 1}"
            source_url = None
        else:
            timestamp = format_range(chunk.start, chunk.end)
            source_url = None
            if metadata.get("source_type", "youtube") == "youtube":
                source_url = (
                    f"https://www.youtube.com/watch?v={payload.video_id}"
                    f"&t={max(0, int(chunk.start))}s"
                )

        sources.append(
            SourceChunk(
                chunk_id=chunk.chunk_id,
                text=chunk.text,
                start=chunk.start,
                end=chunk.end,
                timestamp=timestamp,
                score=item.score,
                url=source_url,
            )
        )
    return ChatResponse(answer=answer, sources=sources)
