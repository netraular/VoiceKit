import os
from pathlib import Path
import subprocess
import sys
import traceback

from .read_aloud import ReadAloud


def show_icon(folder, log, dictation, close):
    import pystray
    from PIL import Image, ImageDraw

    def draw_image(color):
        image = Image.new('RGBA', (64, 64))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((0, 0, 63, 63), radius=15, fill=color)
        draw.rounded_rectangle((24, 8, 40, 37), radius=8, fill='white')
        draw.arc((16, 13, 48, 45), 0, 180, fill='white', width=4)
        draw.line((32, 44, 32, 54), fill='white', width=4)
        draw.line((22, 54, 42, 54), fill='white', width=4)
        return image

    idle, recording = draw_image('#00675f'), draw_image('#c62828')
    items = [
        pystray.MenuItem('Abrir Snagit', lambda: os.startfile(folder), default=True),
        pystray.MenuItem('Ver registro', lambda: os.startfile(log)),
    ]
    reader = ReadAloud(lambda message: icon.notify(message, 'VoiceKit'))
    items += [
        pystray.Menu.SEPARATOR,
        pystray.MenuItem('Leer texto copiado', pystray.Menu(
            pystray.MenuItem('En español', lambda: reader.start('es')),
            pystray.MenuItem('En inglés', lambda: reader.start('en')),
        )),
    ]
    if dictation:
        from .win_input import SHORTCUTS

        def shortcut_item(shortcut):
            return pystray.MenuItem(shortcut, lambda: dictation.choose_shortcut(shortcut), radio=True,
                                    checked=lambda item: dictation.shortcut == shortcut)

        def microphone_item(label, microphone):
            return pystray.MenuItem(label, lambda: dictation.choose_microphone(microphone), radio=True,
                                    checked=lambda item: dictation.microphone == microphone)

        def default_label():
            return f"Predeterminado de Windows: {dictation.default_microphone or 'ninguno'}"

        def microphone_items():
            yield microphone_item(default_label(), None)
            for name in dictation.microphones:
                yield microphone_item(name, name)

        items += [
            pystray.Menu.SEPARATOR,
            pystray.MenuItem('Dictado', lambda: dictation.toggle(), checked=lambda item: dictation.state != 'off'),
            pystray.MenuItem('Atajo de dictado', pystray.Menu(*map(shortcut_item, SHORTCUTS))),
            pystray.MenuItem(lambda item: f'Micrófono: {dictation.microphone or dictation.default_microphone or "ninguno"}',
                             pystray.Menu(microphone_items)),
            pystray.MenuItem('Copiar último dictado', lambda: dictation.copy_last(),
                             enabled=lambda item: bool(dictation.last_text)),
        ]
    items += [pystray.Menu.SEPARATOR, pystray.MenuItem('Salir', lambda: close())]
    icon = pystray.Icon('VoiceKit', idle, 'VoiceKit', pystray.Menu(*items))

    def refresh():
        icon.icon = recording if dictation.state == 'recording' else idle
        icon.update_menu()

    icon.run_detached()
    if dictation:
        dictation.changed = refresh
        refresh()
    return icon


def start_dictation(log):
    try:
        from .dictation import Dictation

        return Dictation(log)
    except Exception:
        traceback.print_exc()
        return None


def main():
    log = Path(os.environ['LOCALAPPDATA']) / 'VideoTranscriptor' / 'snagit-tray.log'
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('a', encoding='utf-8', buffering=1) as output:
        sys.stdout = sys.stderr = output
        try:
            folder = sys.argv[sys.argv.index('--folder') + 1]
            python = Path(sys.executable).with_name('python.exe')
            command = [python, '-u', '-m', 'voicekit.desktop.snagit', *sys.argv[1:]]
            environment = dict(os.environ, PYTHONIOENCODING='utf-8', VOICEKIT_TRAY_PID=str(os.getpid()))
            environment.pop('SNAGIT_TITLE_MODEL', None)
            with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output,
                                  stderr=subprocess.STDOUT, env=environment,
                                  creationflags=subprocess.CREATE_NO_WINDOW) as worker:
                icon = None
                closing = False

                def close():
                    nonlocal closing
                    closing = True
                    # The watcher runs under the venv launcher and may have a transcription running.
                    subprocess.run(['taskkill.exe', '/PID', str(worker.pid), '/T', '/F'], stdout=output,
                                   stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)

                dictation = start_dictation(output)
                try:
                    icon = show_icon(folder, log, dictation, close)
                except Exception:
                    traceback.print_exc()
                result = worker.wait()
                if closing:
                    result = 0
                if dictation:
                    dictation.close()
                if icon:
                    icon.stop()
                return result
        except Exception:
            traceback.print_exc()
            return 1


if __name__ == '__main__':
    sys.exit(main())