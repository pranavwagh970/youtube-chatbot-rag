import pytest

from app.youtube_loader import extract_video_id


VIDEO_ID = "abcDEF_123-"


@pytest.mark.parametrize(
    "value",
    [
        VIDEO_ID,
        f"https://youtu.be/{VIDEO_ID}?t=42",
        f"https://www.youtube.com/watch?v={VIDEO_ID}&list=playlist",
        f"https://youtube.com/shorts/{VIDEO_ID}",
        f"https://www.youtube-nocookie.com/embed/{VIDEO_ID}",
    ],
)
def test_extract_video_id_from_supported_inputs(value):
    assert extract_video_id(value) == VIDEO_ID


@pytest.mark.parametrize(
    "value",
    [
        "https://example.com/watch?v=abcDEF_123-",
        "https://youtu.be/too-short",
        "not a video url",
    ],
)
def test_extract_video_id_rejects_invalid_inputs(value):
    with pytest.raises(ValueError, match="valid YouTube"):
        extract_video_id(value)
