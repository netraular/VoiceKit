"""Dictation for the Windows tray: record with a shortcut, transcribe locally, type at the cursor."""
import json
import os
from pathlib import Path
import queue
import struct
import subprocess
import sys
import threading
import time
import traceback
import wave

import numpy as np

from ..config import ROOT
from ..gpu import try_reserve_gpu
from ..stt.audio_chunks import SAMPLE_RATE
from ..stt.cohere_runtime import cohere_interpreter
from .win_input import SHORTCUTS, Hotkey, modifiers_held, type_text, work_area


SETTINGS = Path(os.environ['LOCALAPPDATA']) / 'VideoTranscriptor' / 'dictation.json'
MIN_SECONDS, MAX_SECONDS = 0.3, 600
FAILED = SETTINGS.with_name('failed-dictations')


def saved_settings():
    try:
        settings = json.loads(SETTINGS.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        settings = {}
    if not isinstance(settings, dict):
        settings = {}
    shortcut = settings.get('shortcut')
    return shortcut if shortcut in SHORTCUTS else next(iter(SHORTCUTS)), settings.get('microphone')


def peak_level(audio):
    samples = np.frombuffer(audio, dtype='<i2').astype(np.float32) / 32768
    return 20 * np.log10(max(float(np.abs(samples).max()), 1e-5))


def save_failed(audio):
    FAILED.mkdir(parents=True, exist_ok=True)
    path = FAILED / time.strftime('%Y%m%d-%H%M%S.wav')
    with wave.open(str(path), 'wb') as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(audio)
    print(f'Dictation audio kept in {path}')
    return path


class Dictation:
    """All state changes happen in one thread, which also owns the on-screen notice."""

    def __init__(self, log):
        self.log = log
        self.state = 'off'
        self.shortcut, self.microphone = saved_settings()
        self.microphones = []
        self.default_microphone = None
        self.last_text = ''
        self.pending = b''
        self.changed = lambda: None
        self.events = queue.Queue()
        self.gpu = self.worker = self.hotkey = self.stream = None
        self.hide_at = None
        threading.Thread(target=self.run, daemon=True).start()

    def toggle(self):
        self.events.put((self.on_toggle,))

    def choose_shortcut(self, shortcut):
        self.events.put((self.on_shortcut, shortcut))

    def choose_microphone(self, microphone):
        self.events.put((self.on_microphone, microphone))

    def copy_last(self):
        subprocess.run(['clip.exe'], input=self.last_text.encode('utf-16'), check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)

    def close(self):
        done = threading.Event()
        self.events.put((self.turn_off,))
        self.events.put((done.set,))
        done.wait(10)

    def run(self):
        import tkinter

        self.root = tkinter.Tk()
        self.root.overrideredirect(True)
        self.root.attributes('-topmost', True)
        # A disabled window cannot take the focus from the text field.
        self.root.attributes('-disabled', True)
        self.label = tkinter.Label(self.root, bg='#202326', fg='white', font=('Segoe UI', 12), padx=18, pady=10,
                                   justify='left')
        self.label.pack()
        self.hide()
        self.events.put((self.register,))
        self.events.put((self.watch_microphones,))
        self.poll()
        self.root.mainloop()

    def poll(self):
        try:
            while True:
                action, *arguments = self.events.get_nowait()
                action(*arguments)
        except queue.Empty:
            pass
        except Exception as error:
            traceback.print_exc()
            self.show(f'Error de dictado: {error}', 8)
        if self.state == 'waiting':
            self.events.put((self.retry_worker,))
        if self.state == 'recording':
            seconds = int(time.monotonic() - self.recording_since)
            self.show(f'● Grabando {seconds // 60}:{seconds % 60:02} · {self.recording_from} · '
                      f'{self.shortcut} para terminar')
            if seconds >= MAX_SECONDS:
                self.finish_recording()
        elif self.hide_at and time.monotonic() > self.hide_at:
            self.hide()
        self.root.after(50, self.poll)

    def show(self, text, seconds=None):
        self.hide_at = time.monotonic() + seconds if seconds else None
        if self.label['text'] != text:
            self.label['text'] = text
        self.root.update_idletasks()
        area = work_area()
        left = area.right - self.root.winfo_reqwidth() - 16
        top = area.bottom - self.root.winfo_reqheight() - 16
        self.root.geometry(f'+{left}+{top}')

    def hide(self):
        # Unmapping and mapping again could take the focus, so it waits off screen.
        self.hide_at = None
        self.root.geometry('+-10000+-10000')

    def set_state(self, state):
        self.state = state
        self.changed()

    def on_toggle(self):
        if self.state != 'off':
            self.turn_off()
            self.show('Dictado desactivado', 2)
            return
        self.set_state('waiting')
        self.start_worker()
        if self.state == 'waiting':
            self.show('El dictado se activará cuando termine la transcripción en curso', 6)
        if not self.hotkey.registered:
            self.register()

    def start_worker(self):
        self.gpu = try_reserve_gpu()
        if self.gpu is None:
            return
        try:
            (command, *options), environment = cohere_interpreter()
            environment['PYTHONIOENCODING'] = 'utf-8'
            self.worker = subprocess.Popen(
                [str(Path(command).with_name('python.exe')), *options, '-u', '-m', 'voicekit.desktop.dictation_worker'],
                cwd=ROOT, env=environment, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError:
            self.turn_off()
            raise
        threading.Thread(target=self.read_replies, args=(self.worker,), daemon=True).start()
        self.set_state('loading')
        self.show('Cargando el dictado...')

    def retry_worker(self):
        if self.state == 'waiting':
            self.start_worker()

    def read_replies(self, worker):
        for line in worker.stdout:
            self.events.put((self.on_reply, worker, json.loads(line)))
        self.events.put((self.on_worker_exit, worker))

    def on_reply(self, worker, reply):
        if worker is not self.worker:
            return
        if self.state == 'loading':
            if 'error' in reply:
                self.turn_off()
                self.show(f"No se pudo cargar el dictado: {reply['error']}", 10)
                return
            self.set_state('ready')
            if self.hotkey.registered:
                self.show(f'Dictado listo · {self.shortcut}', 3)
            else:
                self.show_shortcut_taken()
            return
        self.set_state('ready')
        audio, self.pending = self.pending, b''
        if 'error' in reply:
            print(f"Dictation failed: {reply['error']}")
            self.show(f"No se pudo transcribir: {reply['error']}\nAudio guardado en {save_failed(audio)}", 15)
            return
        print(f"Dictation result: {len(reply['text'])} characters")
        if not reply['text']:
            self.show(f'No se ha detectado voz en {self.recording_from} (nivel máximo {self.peak:.0f} dB).\n'
                      'Puedes elegir otro micrófono en el icono.', 8)
        else:
            self.last_text = reply['text']
            self.changed()
            self.hide()
            self.write(self.last_text + ' ')

    def on_worker_exit(self, worker):
        if worker is self.worker:
            audio, self.pending = self.pending, b''
            self.turn_off()
            saved = f'\nAudio guardado en {save_failed(audio)}' if audio else ''
            self.show(f'El dictado se ha cerrado. Consulta el registro.{saved}', 15)

    def write(self, text):
        # A held modifier would turn the typed letters into shortcuts.
        if modifiers_held():
            self.root.after(50, self.write, text)
            return
        try:
            type_text(text)
        except OSError:
            traceback.print_exc()
            self.show('No se pudo escribir aquí. Usa "Copiar último dictado" en el icono.', 8)

    def register(self):
        self.hotkey = Hotkey(self.shortcut, lambda: self.events.put((self.on_hotkey,)))
        if not self.hotkey.registered:
            self.show_shortcut_taken()
        return self.hotkey.registered

    def show_shortcut_taken(self):
        self.show(f'{self.shortcut} ya está en uso. Elige otro atajo en el icono.', 8)

    def save_settings(self):
        SETTINGS.write_text(json.dumps({'shortcut': self.shortcut, 'microphone': self.microphone}), encoding='utf-8')
        self.changed()

    def on_microphone(self, microphone):
        self.microphone = microphone
        self.save_settings()
        self.show(f"Micrófono: {microphone or 'predeterminado de Windows'}", 3)

    def watch_microphones(self):
        self.root.after(10_000, self.watch_microphones)
        # Refreshing restarts PortAudio, which would cut an open recording.
        if self.stream is None:
            self.refresh_microphones()

    def refresh_microphones(self):
        import sounddevice

        # PortAudio only looks for microphones when it starts.
        sounddevice._terminate()
        sounddevice._initialize()
        api = sounddevice.query_hostapis(0)
        devices = {index: sounddevice.query_devices(index) for index in api['devices']}
        # The first MME input is an alias of the default one.
        inputs = {index: device['name'].strip() for index, device in devices.items()
                  if device['max_input_channels']}
        inputs.pop(min(inputs, default=None), None)
        device = api['default_input_device']
        found = list(dict.fromkeys(inputs.values())), inputs.get(device)
        if found != (self.microphones, self.default_microphone):
            self.microphones, self.default_microphone = found
            self.changed()
        return inputs, device

    def on_shortcut(self, shortcut):
        self.shortcut = shortcut
        self.save_settings()
        if self.hotkey:
            self.hotkey.stop()
            if self.register() and self.state in ('off', 'ready'):
                self.show(f'Nuevo atajo: {shortcut}', 3)

    def on_hotkey(self):
        if self.state == 'off':
            self.on_toggle()
        elif self.state == 'ready':
            self.start_recording()
        elif self.state == 'recording':
            self.finish_recording()
        elif self.state == 'loading':
            self.show('El dictado aún se está cargando...')
        elif self.state == 'waiting':
            self.show('El dictado espera a que termine la transcripción en curso', 6)

    def start_recording(self):
        self.show('Abriendo el micrófono...')
        # Opening the device blocks this thread, so the notice has to be drawn first.
        self.root.update()
        pressed = time.monotonic()
        try:
            import sounddevice

            inputs, device = self.refresh_microphones()
            if self.microphone:
                device = next((index for index, name in inputs.items() if name == self.microphone), None)
                if device is None:
                    raise RuntimeError(f'{self.microphone} no está conectado')
            if device not in inputs:
                raise RuntimeError('Windows no tiene ninguno disponible')
            self.recording_from = inputs[device]
            self.audio = bytearray()
            self.stream = sounddevice.RawInputStream(
                samplerate=SAMPLE_RATE, channels=1, dtype='int16', device=device,
                callback=lambda data, *_: self.audio.extend(data),
            )
            self.stream.start()
        except Exception as error:
            traceback.print_exc()
            self.stop_stream()
            self.show(f'No se pudo usar el micrófono: {error}', 8)
            return
        self.recording_since = time.monotonic()
        print(f'Dictation microphone opened in {self.recording_since - pressed:.2f} s')
        self.set_state('recording')

    def stop_stream(self):
        stream, self.stream = self.stream, None
        if stream:
            stream.close()

    def finish_recording(self):
        self.show('Transcribiendo...')
        self.root.update()
        self.stop_stream()
        audio, self.audio = bytes(self.audio), bytearray()
        if len(audio) < MIN_SECONDS * SAMPLE_RATE * 2:
            self.set_state('ready')
            self.show('Grabación demasiado corta', 2)
            return
        self.peak = peak_level(audio)
        print(f'Dictation audio: {self.recording_from}, {len(audio) / SAMPLE_RATE / 2:.1f} s, peak {self.peak:.1f} dB')
        self.set_state('transcribing')
        self.pending = audio
        self.worker.stdin.write(struct.pack('<I', len(audio)) + audio)
        self.worker.stdin.flush()

    def turn_off(self):
        self.stop_stream()
        self.audio = bytearray()
        self.pending = b''
        worker, self.worker = self.worker, None
        if worker:
            worker.kill()
            worker.wait()
        if self.gpu:
            self.gpu.close()
        self.gpu = None
        self.set_state('off')
        self.hide()
