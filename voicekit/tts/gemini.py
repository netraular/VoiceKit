"""Online speech with the Gemini API, for computers without a suitable GPU."""
import base64
import json
import os
import re
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import wave

from .. import config  # loads .env


URL = 'https://generativelanguage.googleapis.com/v1beta/interactions'
MODEL = 'gemini-3.8-flash-tts'
VOICE = 'Kore'
SAMPLE_RATE = 24_000
MAX_CHARS = 2500


def split_text(text):
    """Split at sentence ends so that long texts fit in several requests."""
    chunk = ''
    for sentence in re.split(r'(?<=[.!?…])\s+|\n+', text):
        if chunk and len(chunk) + len(sentence) >= MAX_CHARS:
            yield chunk
            chunk = ''
        chunk = f'{chunk} {sentence}'.strip()
    if chunk:
        yield chunk


def request_audio(text, voice, key):
    payload = {
        'model': MODEL,
        'input': [{'type': 'user_input', 'content': [{'type': 'text', 'text': text}]}],
        'response_format': {'type': 'audio', 'mime_type': 'audio/l16', 'sample_rate': SAMPLE_RATE},
        'generation_config': {'speech_config': [{'voice': voice}]},
    }
    request = Request(URL, json.dumps(payload).encode(), {'x-goog-api-key': key, 'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=300) as response:
            result = json.load(response)
    except HTTPError as error:
        raise RuntimeError(f'Gemini HTTP {error.code}: {error.read().decode(errors="replace")[:500]}') from error
    audio = b''.join(base64.b64decode(part['data']) for step in result.get('steps', [])
                     for part in step.get('content', []) if part.get('type') == 'audio')
    if not audio:
        raise RuntimeError('Gemini returned no audio')
    return audio


def synthesize(text, output, voice):
    key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not key:
        raise RuntimeError(f'No Gemini API key found. Add GEMINI_API_KEY to {config.ROOT / ".env"} or to the environment.')
    chunks = list(split_text(text))
    parts = []
    for number, chunk in enumerate(chunks, 1):
        print(f'Generating part {number}/{len(chunks)}...', file=sys.stderr)
        parts.append(request_audio(chunk, voice or VOICE, key))
    with wave.open(str(output), 'wb') as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(SAMPLE_RATE)
        target.writeframes(b''.join(parts))
