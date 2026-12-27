import io
import sys

from ..groq_client import GroqClient
from ..media import Segment


MODEL = "whisper-large-v3"

# Audio chunking settings (in milliseconds)
CHUNK_SIZE_MS = 5 * 60 * 1000  # 5 minutes
OVERLAP_MS = 5 * 1000         # 5 seconds


def transcribe(source, language="en", client=None):
    """Transcribe a media file with Groq and return its timed segments."""
    from pydub import AudioSegment

    client = client or GroqClient()
    audio = AudioSegment.from_file(source).set_frame_rate(16000).set_channels(1)
    starts = range(0, len(audio), CHUNK_SIZE_MS)
    segments = []
    for number, start_ms in enumerate(starts, 1):
        print(f"Transcribing chunk {number}/{len(starts)}...", file=sys.stderr)
        buffer = io.BytesIO()
        audio[start_ms:start_ms + CHUNK_SIZE_MS + OVERLAP_MS].export(buffer, format="wav")
        result = client.call(lambda groq: groq.audio.transcriptions.create(
            file=("chunk.wav", buffer.getvalue()),
            model=MODEL,
            response_format="verbose_json",
            language=language,
            timestamp_granularities=["segment"],
        ))
        offset = start_ms / 1000
        # Segments that start in the overlap also appear in the next chunk.
        segments += [
            Segment(offset + segment["start"], offset + segment["end"], segment["text"].strip())
            for segment in result.segments
            if segment["start"] < CHUNK_SIZE_MS / 1000 and segment["text"].strip()
        ]
    return segments
