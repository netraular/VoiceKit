from pathlib import Path


ENGINES = ('breeze', 'gemini')
LANGUAGES = ('en', 'es')


def speak(text, output, *, language='es', engine=None, voice=None, voice_text=None, seed=1895):
    """Write text as speech to a WAV file and return its path. Only the gemini engine uploads the text.

    With breeze, voice is a reference recording and voice_text its exact transcript.
    With gemini, voice is the name of a Gemini voice.
    """
    from ..config import TTS_ENGINE

    engine = engine or TTS_ENGINE
    text, output = text.strip(), Path(output).resolve()
    if not text:
        raise ValueError('The text is empty')
    if language not in LANGUAGES:
        raise ValueError(f'Unsupported language: {language}. Choose one of {", ".join(LANGUAGES)}')
    output.parent.mkdir(parents=True, exist_ok=True)
    if engine == 'breeze':
        from . import breeze

        if bool(voice) != bool(voice_text):
            raise ValueError('A reference voice needs both the recording and its transcript')
        breeze.synthesize(text, output, language, voice, voice_text, seed)
    elif engine == 'gemini':
        from . import gemini

        gemini.synthesize(text, output, voice)
    else:
        raise ValueError(f'Unknown TTS engine: {engine}. Choose one of {", ".join(ENGINES)}')
    return output
