"""Speech to text and text to speech, local or online.

    from voicekit import speak, transcribe
    speak('Hola', 'hola.wav', language='es')
    transcribe('meeting.mp4', language='en').text
"""
from .stt import Transcription, transcribe
from .tts import speak


__all__ = ['Transcription', 'speak', 'transcribe']
