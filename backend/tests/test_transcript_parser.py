import pytest

from app.transcript_parser import parse_transcript


def test_parse_srt_cue_preserves_timing_and_cleans_caption_markup():
    transcript = """1
00:00:01,500 --> 00:00:02,900
Hello <i>world</i> &amp; friends
"""

    segments, has_timestamps = parse_transcript(transcript, transcript_format="srt")

    assert has_timestamps is True
    assert len(segments) == 1
    assert segments[0].text == "Hello world & friends"
    assert segments[0].start == pytest.approx(1.5)
    assert segments[0].end == pytest.approx(2.9)


def test_parse_webvtt_cues():
    transcript = """WEBVTT

00:00:03.000 --> 00:00:04.250
The garden uses a drip line.
"""

    segments, has_timestamps = parse_transcript(transcript, transcript_format="vtt")

    assert has_timestamps is True
    assert segments[0].text == "The garden uses a drip line."
    assert segments[0].start == pytest.approx(3.0)
    assert segments[0].end == pytest.approx(4.25)


def test_parse_plain_text_as_untimed_paragraphs():
    transcript = "First paragraph, continued on another line.\n\nSecond paragraph."

    segments, has_timestamps = parse_transcript(transcript, transcript_format="text")

    assert has_timestamps is False
    assert [segment.text for segment in segments] == [
        "First paragraph, continued on another line.",
        "Second paragraph.",
    ]
    assert all(segment.start is None and segment.end is None for segment in segments)


@pytest.mark.parametrize("transcript", ["", "   ", "\n\t\n"])
def test_parse_empty_transcript_raises(transcript):
    with pytest.raises(ValueError, match="Transcript is empty"):
        parse_transcript(transcript)


def test_parse_invalid_timed_transcript_raises():
    with pytest.raises(ValueError, match="No timed subtitle cues"):
        parse_transcript("WEBVTT\nThis is not a cue", transcript_format="vtt")
