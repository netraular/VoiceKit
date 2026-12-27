"""Paths and settings. Values in the project's .env never replace existing environment variables."""
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / 'input'
OUTPUT = ROOT / 'output'


def load_env(path=ROOT / '.env'):
    if not path.is_file():
        return
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        name, separator, value = line.partition('=')
        if separator and not name.lstrip().startswith('#'):
            os.environ.setdefault(name.strip(), value.strip().strip('"\''))


load_env()

STT_ENGINE = os.environ.get('VOICEKIT_STT_ENGINE') or 'cohere'
TTS_ENGINE = os.environ.get('VOICEKIT_TTS_ENGINE') or 'breeze'
BREEZE_HOME = Path(os.environ.get('VOICEKIT_BREEZE_HOME') or Path.home() / '.local/share/voicekit/breeze').expanduser()
