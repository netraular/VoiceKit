import argparse
from datetime import datetime
from importlib import import_module
import os
from pathlib import Path
import subprocess
import sys

from . import stt, tts
from .config import OUTPUT, ROOT, STT_ENGINE, TTS_ENGINE
from .wsl import WSL, wsl_path


MODULES = {
    'online': ('voicekit.menus', 'online'),
    'local': ('voicekit.menus', 'whisper'),
    'cohere': ('voicekit.stt.cohere', 'main'),
    'snagit': ('voicekit.desktop.snagit', 'main'),
}
LINUX_SCRIPTS = {'qwen4': 'voicekit/text/qwen4.py', 'course': 'extras/ming/generate-course.py'}
PATH_OPTIONS = {'--output', '--source', '--file'}
USAGE = """Usage: voicekit [command] [options]   (without a command: interactive menu)

  tts      Text to WAV (Breeze/hlas on the local GPU, or Gemini online)
  stt      Audio or video to text or subtitles (Cohere, Groq or Whisper)
  prompt   Apply an instruction to text files with Groq
  snagit   Transcribe Snagit recordings, tray icon and dictation (Windows)
  online   Interactive Groq menu
  local    Interactive Whisper menu
  cohere   Cohere with its low-level options
  qwen4    Title and summary of a transcript with local Qwen4
  course   Resume the saved Ming course
  install-voices   Install the local voices for tts (once)

Use "voicekit <command> --help" for the options of each command."""


def fail(parser, error):
    if isinstance(error, ImportError):
        error = f'{error}. Install the dependencies in {ROOT / "requirements.txt"}'
    parser.exit(1, f'{parser.prog}: {error}\n')


def tts_command(args):
    parser = argparse.ArgumentParser(prog='voicekit tts', description='Convert text to a WAV file.')
    parser.add_argument('text', nargs='?', help='Text to read (default: --input or standard input)')
    parser.add_argument('-i', '--input', type=Path, help='UTF-8 text file')
    parser.add_argument('-o', '--output', type=Path, help='WAV path (default: output/tts/<date>.wav)')
    parser.add_argument('-l', '--language', choices=tts.LANGUAGES, default='es')
    parser.add_argument('-e', '--engine', choices=tts.ENGINES, default=TTS_ENGINE)
    parser.add_argument('--voice', help='Reference recording for breeze, or voice name for gemini')
    parser.add_argument('--voice-text', help='Exact transcript of the breeze reference recording')
    parser.add_argument('--seed', type=int, default=1895, help='Only for breeze')
    options = parser.parse_args(args)
    if options.text and options.input:
        parser.error('use either a text or --input')
    try:
        text = options.text or (options.input.read_bytes() if options.input else sys.stdin.buffer.read()).decode('utf-8-sig')
        output = options.output or OUTPUT / 'tts' / f'{datetime.now():%Y-%m-%d_%H-%M-%S}.wav'
        print(tts.speak(text, output, language=options.language, engine=options.engine, voice=options.voice,
                        voice_text=options.voice_text, seed=options.seed))
    except (OSError, ImportError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        fail(parser, error)


def stt_command(args):
    parser = argparse.ArgumentParser(prog='voicekit stt', description='Transcribe an audio or video file.')
    parser.add_argument('source', type=Path)
    parser.add_argument('-o', '--output', type=Path, help='Output file (default: print the text)')
    parser.add_argument('-l', '--language', default='en')
    parser.add_argument('-e', '--engine', choices=stt.ENGINES, default=STT_ENGINE)
    parser.add_argument('-f', '--format', choices=('txt', 'srt'), help='Default: the output extension, or txt')
    options = parser.parse_args(args)
    subtitles = (options.format or (options.output.suffix[1:].lower() if options.output else '')) == 'srt'
    if subtitles and options.engine == 'cohere':
        parser.error('cohere returns no timestamps; use -e groq or -e whisper for subtitles')
    try:
        result = stt.transcribe(options.source, language=options.language, engine=options.engine)
        if not result.text:
            parser.exit(3, 'No speech was found.\n')
        text = (result.srt() if subtitles else result.text).strip() + '\n'
        if options.output:
            options.output.parent.mkdir(parents=True, exist_ok=True)
            options.output.write_text(text, encoding='utf-8')
            print(options.output)
        else:
            sys.stdout.buffer.write(text.encode('utf-8'))
    except Exception as error:  # Each engine has its own error types.
        fail(parser, error)


def prompt_command(args):
    parser = argparse.ArgumentParser(prog='voicekit prompt', description='Apply an instruction to text files with Groq.')
    parser.add_argument('prompt')
    parser.add_argument('files', type=Path, nargs='+', help='Each answer is saved next to its file as .md')
    parser.add_argument('--overwrite', action='store_true')
    options = parser.parse_args(args)
    try:
        from .groq_client import GroqClient
        from .text.prompt import run_prompt

        client = GroqClient()
        for source in options.files:
            output = source.with_suffix('.md')
            if output.exists() and not options.overwrite:
                print(f'Skipped, already exists: {output}', file=sys.stderr)
                continue
            output.write_text(run_prompt(source, options.prompt, client), encoding='utf-8')
            print(output)
    except Exception as error:  # Groq has its own error types.
        fail(parser, error)


def install_voices_command(args):
    if sys.platform == 'win32':
        return run_linux_script('install-voices', args)
    from .tts.install_breeze import main as install_voices

    return install_voices(args)


COMMANDS = {'tts': tts_command, 'stt': stt_command, 'prompt': prompt_command, 'install-voices': install_voices_command}


def linux_args(args):
    converted = []
    for index, arg in enumerate(args):
        option, separator, value = arg.partition('=')
        if index and args[index - 1] in PATH_OPTIONS:
            converted.append(wsl_path(arg))
        elif option in PATH_OPTIONS and separator:
            converted.append(option + separator + wsl_path(value))
        else:
            converted.append(arg)
    return converted


def run_linux_script(command, args):
    if sys.platform == 'win32':
        return subprocess.run([*WSL, '--cd', str(ROOT), '--exec', 'python3', '-m', 'voicekit', command,
                               *linux_args(args)]).returncode
    python = Path(sys.executable)
    if command == 'course':
        python = Path.home() / '.local/share/video-transcriptor/tts/.venv/bin/python'
        if not python.is_file():
            print('Ming runtime missing. See extras/ming/README.md for setup.', file=sys.stderr)
            return 1
    return subprocess.run([python, ROOT / LINUX_SCRIPTS[command], *args]).returncode


def run(command, *args):
    if command in COMMANDS:
        return COMMANDS[command](args)
    if command in LINUX_SCRIPTS:
        return run_linux_script(command, args)
    sys.argv = [f'voicekit {command}', *args]
    module, function = MODULES[command]
    return getattr(import_module(module), function)()


def menu():
    print('=== VoiceKit ===\n')
    print(f'  [1] Text to speech        ({TTS_ENGINE})')
    print('  [2] Online                (Groq API: transcribe, or run a prompt over text)')
    print('  [3] Whisper               (local subtitles)')
    print('  [4] Snagit                (transcribe the latest video on CUDA)')
    print('  [5] Snagit                (watch for new videos and transcribe on CUDA)')
    print('  [6] Qwen4                 (title and summary from a transcript)')
    print('  [7] Course                (resume the saved Ming course)')
    print(f'  [8] Speech to text        ({STT_ENGINE}, one file to plain text)\n')
    choices = {'2': ['online'], '3': ['local'], '4': ['snagit'], '5': ['snagit', '--watch'], '7': ['course']}
    while True:
        choice = input('Enter your choice (1-8): ').strip()
        if choice in choices:
            return run(*choices[choice])
        if choice == '1':
            source = input('Text, or path of a text file: ').strip().strip('"')
            language = input('Language, es or en [es]: ').strip() or 'es'
            if source:
                is_file = len(source) < 1000 and os.path.isfile(source)
                return run('tts', '-l', language, *(['-i', source] if is_file else ['--', source]))
        elif choice == '6':
            transcript = input('Transcript path: ').strip().strip('"')
            if transcript:
                return run('qwen4', '--file', transcript, '--summary')
        elif choice == '8':
            source = input('Audio or video path: ').strip().strip('"')
            language = input('Language [en]: ').strip() or 'en'
            if source:
                output = OUTPUT / 'stt' / f'{Path(source).stem}_{datetime.now():%Y-%m-%d_%H-%M-%S}.txt'
                return run('stt', source, '-l', language, '-o', str(output))
        else:
            print('Invalid choice. Please enter a number from 1 to 8.')


def main():
    try:
        if len(sys.argv) < 2:
            return menu()
        command, *args = sys.argv[1:]
        if command in COMMANDS or command in LINUX_SCRIPTS or command in MODULES:
            return run(command, *args)
        if command in ('-h', '--help'):
            print(USAGE)
            return 0
        print(f'Unknown command: {command}\n\n{USAGE}', file=sys.stderr)
        return 2
    except (KeyboardInterrupt, EOFError):
        print('\nOperation cancelled by user.')
        return 130
