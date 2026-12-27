"""Interactive menus to process files or folders with Groq or with local Whisper."""
import os
from pathlib import Path

from .config import INPUT, OUTPUT
from .groq_client import GroqClient, is_rate_limit_error
from .media import MEDIA_EXTENSIONS, TEXT_EXTENSIONS, collect_files, normalize_input_path, to_srt


def confirm(question):
    return input(f"{question} (y/n): ").strip().lower() == "y"


def valid_files(paths, extensions):
    files = []
    for path in filter(None, map(normalize_input_path, paths)):
        if not os.path.isfile(path):
            print(f"Warning: File '{path}' does not exist. Skipping.")
        elif Path(path).suffix.lower() not in extensions:
            print(f"Warning: Unsupported extension in '{path}'. Supported: {', '.join(sorted(extensions))}")
        else:
            files.append(path)
    return list(dict.fromkeys(files))


def select_files(extensions, output_path):
    """Ask for files or a folder and return the ones to process."""
    print("\nSelect input source:")
    print("1. Specific file(s)")
    print("2. Folder")
    if input("Choice [2]: ").strip() == "1":
        files = valid_files(input("Enter one or more file paths separated by ';': ").split(";"), extensions)
    else:
        print(f"\nDefault directory: {INPUT}")
        folder = INPUT if confirm("Use default directory?") else normalize_input_path(input("Enter the directory path: "))
        if not os.path.isdir(folder):
            print(f"Error: Directory '{folder}' does not exist.")
            return []
        files = collect_files(folder, confirm("Search recursively in subfolders?"), extensions)
        if confirm("Process only files without an existing result?"):
            pending = [path for path in files if not output_path(path).exists()]
            if len(pending) < len(files):
                print(f"Skipping {len(files) - len(pending)} file(s) with an existing result.")
            files = pending
    print(f"\nFound {len(files)} file(s)." if files else "No supported files found for processing.")
    return files


def process_files(files, output_path, process):
    for number, path in enumerate(files, 1):
        print(f"\n[{number}/{len(files)}] Processing: {path}")
        output = output_path(path)
        if output.exists() and not confirm(f"Output file already exists for {os.path.basename(path)}. Overwrite?"):
            print("Skipping...")
            continue
        try:
            text = process(path)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text, encoding="utf-8")
        except Exception as error:
            print(f"Error: {error}")
            if is_rate_limit_error(error):
                print("No more API keys available after rate limit error. Stopping process.")
                return 1
            print("Skipping this file.")
            continue
        print(f"Saved at: {output}")
    print("\nAll files processed.")
    return 0


def online():
    try:
        client = GroqClient()
    except RuntimeError as error:
        print(f"Error: {error}")
        return 1

    print("Select operation mode:")
    print("1. Transcribe audio/video")
    print("2. Run prompt over text/subtitle files")
    if input("Choice [1]: ").strip() == "2":
        from .text.prompt import run_prompt

        prompt = input("Enter the prompt to apply to selected files: ").strip()
        if not prompt:
            print("Error: Prompt cannot be empty.")
            return 1

        def answer_path(path):
            return Path(path).with_suffix(".md")

        return process_files(select_files(TEXT_EXTENSIONS, answer_path), answer_path,
                             lambda path: run_prompt(path, prompt, client))

    from .stt.groq_online import transcribe

    language = input("Enter language code (default 'en'): ").strip() or "en"
    print("\nSelect output format:")
    print("1. Subtitles (SRT)")
    print("2. Plain Text (TXT)")
    extension = ".txt" if input("Choice [1]: ").strip() == "2" else ".srt"

    def transcript_path(path):
        return Path(path).with_suffix(extension)

    def process(path):
        segments = transcribe(path, language, client)
        return to_srt(segments) if extension == ".srt" else "".join(f"{segment.text}\n" for segment in segments)

    return process_files(select_files(MEDIA_EXTENSIONS, transcript_path), transcript_path, process)


def whisper():
    from .stt.whisper_local import transcribe

    language = input("Enter language code (default 'en'): ").strip() or "en"

    def subtitle_path(path):
        return OUTPUT / f"{Path(path).stem}.srt"

    return process_files(select_files(MEDIA_EXTENSIONS, subtitle_path), subtitle_path,
                         lambda path: to_srt(transcribe(path, language)))
