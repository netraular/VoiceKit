from functools import lru_cache

from ..media import Segment


# Options: "tiny", "base", "small", "medium", "large", "large-v2", "large-v3"
# Larger models are more accurate but require more VRAM and are slower.
MODEL = "medium"


@lru_cache(maxsize=1)
def load_model():
    import whisper

    return whisper.load_model(MODEL)


def transcribe(source, language="en"):
    """Transcribe a media file with local Whisper and return its timed segments."""
    result = load_model().transcribe(str(source), verbose=True, language=language)
    return [Segment(segment["start"], segment["end"], segment["text"].strip()) for segment in result["segments"]]
