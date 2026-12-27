"""Local speech with Breeze-TTS-2.cpp: the original model for English and hlas-1 for Spanish."""
import os
from pathlib import Path
import subprocess
import sys

from ..config import BREEZE_HOME, ROOT
from ..gpu import reserved_gpu
from ..wsl import WSL, wsl_path


FREE_MIB = 4200
VOICES = Path(__file__).with_name('voices')
MODELS = {'en': 'breeze-tts-2-q8_0.gguf', 'es': 'hlas-1-q8_0.gguf'}
REFERENCE_TEXTS = {
    'en': 'Every winter, the lighthouse keeper wrote a letter to a sister he had not seen in twelve years. '
          'He described the storms, the price of bread, and the ships that passed without stopping.',
    'es': 'Le hablaba de las tormentas, del precio del pan y de los barcos que pasaban sin detenerse.',
}


def synthesize(text, output, language, voice, voice_text, seed):
    if sys.platform == 'win32':
        command = [*WSL, '--cd', str(ROOT), '--exec', 'python3', '-m', 'voicekit', 'tts', '-e', 'breeze', '-l', language,
                   '-o', wsl_path(output), '--seed', str(seed)]
        if voice:
            command += ['--voice', wsl_path(voice), '--voice-text', voice_text]
        with reserved_gpu():
            result = subprocess.run(command, input=text.encode('utf-8'), capture_output=True,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            detail = result.stderr.decode('utf-8', errors='replace').strip()[-500:]
            raise RuntimeError(f'Breeze in WSL exited with code {result.returncode}: {detail}')
        return

    engine, model = BREEZE_HOME / 'bin' / 'breeze-cli', BREEZE_HOME / 'models' / MODELS[language]
    for path in (engine, model):
        if not path.is_file():
            raise RuntimeError(f'Breeze is not installed: {path} is missing. Run: python3 main.py install-voices')
    memory = subprocess.run(['nvidia-smi', '--id=0', '--query-gpu=memory.free', '--format=csv,noheader,nounits'],
                            capture_output=True, text=True, check=True).stdout
    if int(memory) < FREE_MIB:
        raise RuntimeError(f'Breeze needs {FREE_MIB} MiB of free GPU memory and only {memory.strip()} MiB is available. '
                           'Turn off dictation or wait for the current transcription')
    environment = dict(os.environ, LD_LIBRARY_PATH=f'{BREEZE_HOME / "lib"}:/usr/lib/wsl/lib')
    result = subprocess.run([
        str(engine), str(model), '--text', text,
        '--ref-audio', str(voice or VOICES / f'{language}.wav'), '--ref-text', voice_text or REFERENCE_TEXTS[language],
        '--seed', str(seed), '--output', str(output),
    ], env=environment, stdout=subprocess.DEVNULL)
    if result.returncode:
        raise RuntimeError(f'Breeze exited with code {result.returncode}')
