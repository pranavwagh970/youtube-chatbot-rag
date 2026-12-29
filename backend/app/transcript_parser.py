import html
import re

from app.youtube_loader import TranscriptSegment


TIME_VALUE = r"(?:\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{1,3}"
TIMING_LINE_RE = re.compile(
    rf"^\s*(?P<start>{TIME_VALUE})\s*-->\s*(?P<end>{TIME_VALUE})(?:\s+.*)?$"
)
TAG_RE = re.compile(r"<[^>]*>")


def _parse_time(value: str) -> float:
    clock, milliseconds = value.replace(",", ".").split(".", maxsplit=1)
    parts = [int(part) for part in clock.split(":")]
    if len(parts) == 3:
        hours, minutes, seconds = parts
    elif len(parts) == 2:
        hours = 0
        minutes, seconds = parts
    else:
        raise ValueError("Subtitle timestamp has an unsupported format.")

    return hours * 3600 + minutes * 60 + seconds + int(milliseconds.ljust(3, "0")[:3]) / 1000


def _clean_caption_text(value: str) -> str:
    without_tags = TAG_RE.sub("", value)
    return " ".join(html.unescape(without_tags).split())


def _parse_timed_transcript(lines: list[str]) -> list[TranscriptSegment]:
    segments: list[TranscriptSegment] = []
    start: float | None = None
    end: float | None = None
    caption_lines: list[str] = []

    def flush() -> None:
        nonlocal caption_lines, start, end
        if start is not None and end is not None:
            text = _clean_caption_text(" ".join(caption_lines))
            if text:
                segments.append(TranscriptSegment(text=text, start=start, duration=max(0.0, end - start)))
        caption_lines = []
        start = None
        end = None

    for line in lines:
        timing = TIMING_LINE_RE.match(line)
        if timing:
            flush()
            start = _parse_time(timing.group("start"))
            end = _parse_time(timing.group("end"))
        elif start is not None:
            if line.strip():
                caption_lines.append(line)
            else:
                flush()

    flush()
    return segments


def parse_transcript(
    transcript: str,
    transcript_format: str = "auto",
) -> tuple[list[TranscriptSegment], bool]:
    """Parse pasted text or SRT/WebVTT captions into transcript segments."""
    cleaned = transcript.replace("\ufeff", "").strip()
    if not cleaned:
        raise ValueError("Transcript is empty. Paste text or choose a subtitle file.")

    lines = cleaned.splitlines()
    detected_timing = any(TIMING_LINE_RE.match(line) for line in lines)
    use_timestamps = transcript_format in {"srt", "vtt"} or (
        transcript_format == "auto" and detected_timing
    )

    if use_timestamps:
        segments = _parse_timed_transcript(lines)
        if not segments:
            raise ValueError(
                "No timed subtitle cues were found. Check that the file is a valid .vtt or .srt subtitle."
            )
        return segments, True

    paragraphs = [" ".join(part.split()) for part in re.split(r"\n\s*\n", cleaned)]
    paragraphs = [paragraph for paragraph in paragraphs if paragraph]
    if not paragraphs:
        paragraphs = [" ".join(cleaned.split())]

    segments = [
        TranscriptSegment(text=paragraph, start=None, duration=None)
        for paragraph in paragraphs
    ]
    return segments, False
