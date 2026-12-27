"""Find the separate Python environment that has Cohere's CUDA packages and run it as a subprocess."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from ..config import ROOT
from ..gpu import reserved_gpu
from ..wsl import in_wsl, windows_path


NO_SPEECH_EXIT = 3


def cohere_interpreter():
    environment = os.environ.copy()
    if sys.flags.no_site:
        return [sys.executable, '-S'], environment
    venv = ROOT / '.venv-cohere' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if venv.is_file():
        return [str(venv)], environment
    # The caller may be another project with an incompatible Python version.
    project_python = ROOT / 'venv' / 'Scripts' / 'python.exe'
    python = str(project_python) if os.name == 'nt' and project_python.is_file() else sys.executable
    if local_app_data := environment.get('LOCALAPPDATA'):
        benchmark = Path(local_app_data) / 'VideoTranscriptor' / 'model-benchmark'
        packages = [benchmark / name for name in ('cohere-audio124', 'cohere-cuda124', 'cohere-deps', 'python-deps')]
        cache = benchmark / 'hf-cache'
        if all(path.is_dir() for path in packages) and (cache / 'models--CohereLabs--cohere-transcribe-2.0').is_dir():
            environment['PYTHONPATH'] = os.pathsep.join(map(str, packages))
            environment['HF_HUB_CACHE'] = str(cache)
            return [python, '-S'], environment
    return [python], environment


def transcribe(source, language='en'):
    """Return the transcript of a media file, or an empty string if it has no speech."""
    source = Path(source).resolve()
    windows_python = ROOT / 'venv' / 'Scripts' / 'python.exe'
    with TemporaryDirectory() as directory:
        output = Path(directory) / 'transcript.txt'
        if in_wsl() and windows_python.is_file() and not (ROOT / '.venv-cohere' / 'bin' / 'python').is_file():
            result = subprocess.run([str(windows_python), '-m', 'voicekit', 'stt', windows_path(source), '-e', 'cohere',
                                     '-l', language, '-o', windows_path(output)], cwd=ROOT, stdout=subprocess.DEVNULL)
        else:
            interpreter, environment = cohere_interpreter()
            with reserved_gpu():
                result = subprocess.run([*interpreter, '-m', 'voicekit.stt.cohere', str(source), '--output', str(output),
                                         '--language', language], cwd=ROOT, env=environment,
                                        stdout=subprocess.DEVNULL)
        if result.returncode == NO_SPEECH_EXIT:
            return ''
        if result.returncode:
            raise RuntimeError(f'Cohere exited with code {result.returncode}')
        return output.read_text(encoding='utf-8').strip()
