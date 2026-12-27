from dataclasses import dataclass
from pathlib import Path


ENGINES = ('cohere', 'groq', 'whisper')


@dataclass(frozen=True)
class Transcription:
    text: str
    segments: tuple = ()  # Cohere returns text only.

    def srt(self):
        from ..media import to_srt

        if self.text and not self.segments:
            raise ValueError('This engine returns no timestamps; use groq or whisper for subtitles')
        return to_srt(self.segments)


def transcribe(source, *, language='en', engine=None):
    """Transcribe an audio or video file. Only the groq engine uploads it."""
    from ..config import STT_ENGINE

    engine = engine or STT_ENGINE
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f'Input file not found: {source}')
    if engine == 'cohere':
        from .cohere_runtime import transcribe as run

        return Transcription(run(source, language))
    if engine == 'groq':
        from .groq_online import transcribe as run
    elif engine == 'whisper':
        from .whisper_local import transcribe as run
    else:
        raise ValueError(f'Unknown STT engine: {engine}. Choose one of {", ".join(ENGINES)}')
    segments = tuple(run(source, language))
    return Transcription('\n'.join(segment.text for segment in segments), segments)
