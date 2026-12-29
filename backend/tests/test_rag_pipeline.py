from pathlib import Path

from app.config import Settings
from app.rag_pipeline import RAGPipeline, VideoIndex
from app.rag_types import RAGChunk
from app.storage import IndexStorage
from app.youtube_loader import TranscriptSegment


def make_pipeline(tmp_path: Path, **settings_updates) -> RAGPipeline:
    settings = Settings(_env_file=None, index_dir=tmp_path, **settings_updates)
    return RAGPipeline(settings=settings, storage=IndexStorage(tmp_path))


def test_chunking_keeps_chunk_ids_and_source_time_ranges(tmp_path):
    pipeline = make_pipeline(tmp_path, chunk_size=90, chunk_overlap=15)
    segments = [
        TranscriptSegment(
            text="Seedlings need regular water and gentle morning light. " * 4,
            start=0.0,
            duration=8.0,
        ),
        TranscriptSegment(
            text="Compost improves soil structure and helps roots retain moisture. " * 4,
            start=8.0,
            duration=9.0,
        ),
    ]

    chunks = pipeline._chunk_transcript(segments)

    assert len(chunks) > 2
    assert [chunk.chunk_id for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.text for chunk in chunks)
    assert all(chunk.start is not None and chunk.end is not None for chunk in chunks)
    assert all(chunk.end >= chunk.start for chunk in chunks)
    assert chunks[0].start == 0.0


def test_vector_retrieval_preserves_index_order_and_scores(tmp_path):
    class FakeFaissIndex:
        def search(self, query_vectors, top_k):
            assert top_k == 2
            return [[0.91, 0.63]], [[1, 0]]

    pipeline = make_pipeline(tmp_path, retrieval_mode="vector")
    pipeline._loaded_indexes["demo"] = VideoIndex(
        index=FakeFaissIndex(),
        chunks=[
            RAGChunk(chunk_id=0, text="water cistern", start=0.0, end=4.0),
            RAGChunk(chunk_id=1, text="soil sensor threshold", start=4.0, end=9.0),
        ],
    )
    pipeline._embed = lambda texts: [[0.0] for _ in texts]

    retrieved = pipeline.retrieve("demo", "soil sensor threshold", top_k=2)

    assert [item.chunk.chunk_id for item in retrieved] == [1, 0]
    assert [item.score for item in retrieved] == [0.91, 0.63]


def test_keyword_fallback_returns_best_overlap_first(tmp_path):
    pipeline = make_pipeline(tmp_path, retrieval_mode="keyword")
    pipeline._loaded_indexes["demo"] = VideoIndex(
        index=None,
        chunks=[
            RAGChunk(chunk_id=0, text="Soil moisture changes after rainwater reaches the bed.", start=0.0, end=3.0),
            RAGChunk(chunk_id=1, text="A soil sensor checks moisture levels.", start=3.0, end=7.0),
        ],
    )

    retrieved = pipeline.retrieve("demo", "soil sensor moisture", top_k=2)

    assert retrieved[0].chunk.chunk_id == 1
    assert retrieved[0].score > retrieved[1].score
