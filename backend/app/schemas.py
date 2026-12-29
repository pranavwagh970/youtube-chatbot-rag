from typing import Literal

from pydantic import BaseModel, Field


class LoadVideoRequest(BaseModel):
    youtube_url: str = Field(..., min_length=1)
    language: str = Field(default="en", min_length=2, max_length=12)
    force_refresh: bool = False


class LoadTranscriptRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    transcript: str = Field(..., min_length=1, max_length=2_000_000)
    transcript_format: Literal["auto", "text", "srt", "vtt"] = "auto"
    input_method: Literal["paste", "upload"] = "paste"


class VideoLoadResponse(BaseModel):
    video_id: str
    title: str
    chunks: int
    cached: bool
    message: str
    source_type: str = "youtube"
    has_timestamps: bool = True


class StoredVideo(BaseModel):
    video_id: str
    title: str
    chunks: int
    source_type: str = "youtube"
    has_timestamps: bool = True


class StoredVideosResponse(BaseModel):
    videos: list[StoredVideo]


class ChatRequest(BaseModel):
    video_id: str = Field(..., min_length=1)
    question: str = Field(..., min_length=1, max_length=2_000)
    top_k: int = Field(default=4, ge=1, le=8)


class SourceChunk(BaseModel):
    chunk_id: int
    text: str
    start: float | None
    end: float | None
    timestamp: str
    score: float
    url: str | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceChunk]


class HealthResponse(BaseModel):
    status: str
