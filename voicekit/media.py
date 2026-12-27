from dataclasses import dataclass
import datetime
from pathlib import Path


MEDIA_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".flac", ".mp3", ".mpga", ".m4a", ".ogg", ".wav"}
TEXT_EXTENSIONS = {".txt", ".srt"}


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str


def normalize_input_path(path):
    """Normalize a user-provided path and strip wrapping quotes."""
    cleaned = path.strip()
    if cleaned.startswith('"') and cleaned.endswith('"'):
        cleaned = cleaned[1:-1]
    return cleaned


def collect_files(target_dir, recursive, extensions):
    """Collect files with the given extensions, optionally including subfolders."""
    paths = Path(target_dir).rglob("*") if recursive else Path(target_dir).iterdir()
    return sorted(str(path) for path in paths if path.suffix.lower() in extensions and path.is_file())


def format_srt_time(seconds):
    """Converts seconds (float) to SRT time format HH:MM:SS,ms"""
    delta = datetime.timedelta(seconds=seconds)
    hours, remainder = divmod(delta.seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    milliseconds = delta.microseconds // 1000
    return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"


def to_srt(segments):
    return "".join(
        f"{index}\n{format_srt_time(segment.start)} --> {format_srt_time(segment.end)}\n{segment.text}\n\n"
        for index, segment in enumerate(segments, 1)
    )
