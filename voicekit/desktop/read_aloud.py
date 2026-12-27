"""Read the clipboard text aloud from the tray and keep the WAV file."""
from datetime import datetime
import os
import subprocess
import threading
import traceback

from ..config import OUTPUT, TTS_ENGINE
from ..gpu import try_reserve_gpu
from ..tts import speak


def clipboard_text():
    script = '[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); Get-Clipboard -Raw'
    return subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                          capture_output=True, check=True, encoding='utf-8',
                          creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()


class ReadAloud:
    def __init__(self, notify):
        self.notify = notify
        self.busy = False

    def start(self, language):
        if not self.busy:
            self.busy = True
            threading.Thread(target=self.run, args=(language,), daemon=True).start()

    def run(self, language):
        try:
            text = clipboard_text()
            if not text:
                self.notify('No hay texto copiado.')
                return
            if TTS_ENGINE == 'breeze':
                gpu = try_reserve_gpu()
                if gpu is None:
                    self.notify('La GPU está ocupada. Desactiva el dictado o espera a que termine la transcripción.')
                    return
                gpu.close()
            self.notify('Generando el audio...')
            output = OUTPUT / 'tts' / f'{datetime.now():%Y-%m-%d_%H-%M-%S}.wav'
            os.startfile(speak(text, output, language=language))
        except Exception as error:
            traceback.print_exc()
            self.notify(f'No se pudo generar el audio: {error}'[:250])
        finally:
            self.busy = False
