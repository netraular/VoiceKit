# VoiceKit

Speech to text and text to speech, on the local GPU or through online APIs. It works as a Windows desktop app (tray icon), as a command and as a Python library.

| | Local | Online |
| --- | --- | --- |
| Text to speech | Breeze-TTS-2 (English), hlas-1 (Spanish) | Gemini (`GEMINI_API_KEY`) |
| Speech to text | Cohere, Whisper | Groq (`GROQ_API_KEY`) |

The Breeze and hlas weights are for research and non-commercial use only.

## Quick start: text to speech

This is all you need to create audio files. The voices run on this computer and no text leaves it.

1. Check the requirements: Python 3.10 or later and an NVIDIA GPU with 4.2 GB of free memory. On Windows, also WSL with Ubuntu (`wsl --install -d Ubuntu`).
2. Install the build tools once, in Ubuntu: `sudo apt install git curl cmake g++`.
3. Install the voices once, from this folder. It downloads about 12 GB, compiles the engine and keeps 8 GB. If it stops, run it again to continue.

   ```bash
   python main.py install-voices
   ```

4. Save the text as UTF-8 and create the audio:

   ```bash
   python main.py tts -i script.txt -l es -o script.wav
   ```

Use `python3` instead of `python` on Linux or WSL.

| Option | Meaning |
| --- | --- |
| `-l es`, `-l en` | Language of the text. Spanish is the default. |
| `-o file.wav` | Output, replaced if it exists. Without it, the audio goes to `output/tts/`. |
| `--voice me.wav --voice-text "..."` | Imitate another voice, from a short recording and its exact transcript. Use only voices you have permission for. |
| `--seed 7` | Another take of the same text. |

Long texts are split automatically. For several audios, run the command once per file. If it reports too little GPU memory, turn off **Dictado** in the tray icon or close other programs that use the GPU.

Without a suitable GPU, use [Gemini](#settings-and-api-keys) instead.

## Use

Run from this folder with `python main.py`, which opens a menu, or give a command:

```powershell
python main.py tts "Hola, esto es una prueba." -o hola.wav
python main.py tts -i script.txt -l en -o script.wav
python main.py stt meeting.mp4 -l en -o meeting.txt
python main.py stt meeting.mp4 -e groq -o meeting.srt
python main.py prompt "Summarize in five points" meeting.txt
```

`tts` and `stt` use the default engines unless `-e` is given. `tts` also reads standard input, and `stt` prints the text if there is no `-o`. Cohere returns no timestamps, so subtitles need `-e groq` or `-e whisper`. `python main.py --help` lists the other commands.

### From other projects

Install it in the environment of the other project, from Windows or WSL:

```bash
pip install -e /path/to/voicekit            # local engines
pip install -e "/path/to/voicekit[online]"  # also Groq
```

This adds the `voicekit` command and the library:

```python
from voicekit import speak, transcribe

speak("Hola", "hola.wav", language="es")
transcribe("meeting.mp4", language="en").text
transcribe("meeting.mp4", language="en", engine="groq").srt()
```

Without installing anything, `python3 /path/to/voicekit/main.py tts ...` also works. From Windows, Breeze runs in WSL. From WSL, Cohere runs in the project's Windows environment (`venv`).

### Desktop app

`python main.py snagit --install-startup` starts the tray icon now and at every sign-in. It transcribes [Snagit recordings](#snagit-recordings), types [dictation](#dictation) and reads the copied text aloud (**Leer texto copiado**). The audio is kept in `output/tts`.

**Salir** in the tray menu closes the app, including any dictation or transcription in progress. It starts again at the next sign-in; to open it sooner, run the same command.

## Setup

Python 3.10 or later (3.12 recommended) and FFmpeg on `PATH`. On Windows:

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

`requirements.txt` installs everything except the local GPU engines. For the online engines only, use `pip install -e ".[online]"`.

### Settings and API keys

Create a `.env` file in this folder. It is not part of Git.

```ini
GROQ_API_KEY="gsk_..."
GEMINI_API_KEY="..."
```

`GROQ_API_KEY_2` and `GROQ_API_KEY_3` are optional and used when the previous key is rate limited. On a computer without a suitable GPU, make the online engines the default:

```ini
VOICEKIT_STT_ENGINE=groq
VOICEKIT_TTS_ENGINE=gemini
```

Text and audio only leave the computer with `groq`, `gemini`, `online` or `prompt`. On Gemini's free tier, Google can use the text to improve its products. The Snagit watcher and dictation always use local Cohere.

### Local voices

`python main.py install-voices` does everything in this section; [install_breeze.py](voicekit/tts/install_breeze.py) has the exact versions and steps. Cohere and Breeze do not fit together in 6 GB of GPU memory, so turn off dictation before using the voices.

The files are in Ubuntu, in `~/.local/share/voicekit/breeze` or in `VOICEKIT_BREEZE_HOME`:

```text
bin/breeze-cli
lib/       libggml*.so.0 and the CUDA 12 runtime: libcudart, libcublas, libcublasLt
models/    breeze-tts-2-q8_0.gguf and hlas-1-q8_0.gguf
```

The engine is [Breeze-TTS-2.cpp](https://github.com/HoppouAI/Breeze-TTS-2.cpp). The Spanish model is [cekal/hlas-1](https://huggingface.co/cekal/hlas-1), converted to its format. The default voices are the recordings in [voicekit/tts/voices](voicekit/tts/voices).

### Whisper

Whisper is included in `requirements.txt`. For an NVIDIA GPU, install the PyTorch build for your CUDA version from the [PyTorch site](https://pytorch.org/get-started/locally/). The model is `medium`; change `MODEL` in [whisper_local.py](voicekit/stt/whisper_local.py) to use another.

## Structure

```text
voicekit/
  cli.py, menus.py   commands and interactive menus
  stt/               Cohere, Groq and Whisper
  tts/               Breeze/hlas and its installer, Gemini, and the default voices
  text/              Groq prompts and Qwen4 titles
  desktop/           tray icon, dictation, Snagit watcher, reading aloud
extras/ming/         generator of the statistics course, see its README
docs/                ASR benchmark (HTML and Markdown)
tests/               unit tests
input/, output/      your files and the results, not part of Git
```

To extend it:

- **Engine:** add a module to `stt/` or `tts/`, then its name to `ENGINES` and a branch to `transcribe` or `speak` in that folder's `__init__.py`. The command, the library and the `.env` defaults pick it up.
- **Command:** add a function to `COMMANDS` in `cli.py`, or a module with its own `main()` to `MODULES`, and a line to `USAGE`.
- **Desktop feature:** add a module to `desktop/` and its menu item to `tray.py`.
- **One-off script:** put it in its own folder in `extras/`.

## Cohere on NVIDIA CUDA

The separate Cohere command writes a plain-text transcript. Use FFmpeg on `PATH` and a separate Python 3.12 environment with matching CUDA builds of PyTorch and TorchAudio. The benchmark used these CUDA 12.4 builds:

```powershell
python -m pip install torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124
python -m pip install transformers==5.27.0 accelerate jinja2
hf download CohereLabs/cohere-transcribe-2.0
python main.py cohere "input\meeting.mp4" --language en
```

The command reads cached weights and keeps the recording local. Use `--checkpoint` to point to an existing checkpoint directory. The default output is `output/<name>.cohere.txt`; an existing transcript is not overwritten.

Audio chunks are at most 24 seconds on the first pass. The splitter looks for a quiet point in the last four seconds; if it cannot find one, it gives the adjacent chunks 1.5 seconds of overlap and joins them using Cohere's word timestamps. If alignment is incomplete, the overlap text is retained rather than discarded. This reduces cut-word errors but does not guarantee a perfect join.

The default PyTorch allocator limit is 4,428 MiB. The `--cuda-budget-mib` option accepts 4,400 to 4,550 MiB, and the command reduces the selected limit if needed to leave 350 MiB of reported free memory outside the budget. This is not a total GPU memory cap. The command requires at least 4,750 MiB free as reported by CUDA before loading the model.

If inference runs out of CUDA memory, the command clears the unused allocator cache and restarts transcription once with chunks of at most 16 seconds. It keeps the same loaded model and memory limit. If the model cannot load or the retry also fails, close GPU-heavy applications and try again. There is no CPU inference fallback.

## Dictation

The same tray icon can type what you say, in Spanish, into any Windows application. Install the microphone library once with `pip install -r requirements.txt` (or `pip install sounddevice`) and restart the tray task.

1. Press the shortcut, or choose **Dictado** in the tray menu, and wait for the notice that it is ready.
2. Press the shortcut, speak, and press it again. The text is typed at the cursor when transcription ends; it is not real time.
3. Choose **Dictado** again to free the GPU.

**Atajo de dictado** changes the shortcut: `AltGr+D` (default, same as `Ctrl+Alt+D`), `Ctrl+Alt+Espacio`, `Ctrl+Mayús+F9` or `Pausa`. **Copiar último dictado** recovers the text if it was typed in the wrong place. A recording stops by itself after ten minutes.

If no speech is found, check the microphone named in the notice and choose another one in **Micrófono**. The log records the microphone, duration and peak level of each dictation, never its text.

Dictation uses the local Cohere model and needs the CUDA setup above. It starts turned off and keeps about 4.6 GiB of GPU memory while on. New Snagit recordings wait until it is turned off; if one is being transcribed, dictation starts when it ends. Audio stays in memory. Only if transcription fails, it is saved in `%LOCALAPPDATA%\VideoTranscriptor\failed-dictations`; transcribe it with `python main.py stt <file> -l es` and delete it afterwards. Windows does not allow typing into applications run as administrator.

## Snagit Recordings

On Windows, start a background watcher now and at every sign-in:

```powershell
.\venv\Scripts\python.exe main.py snagit --install-startup
```

The default folder is `%USERPROFILE%\Desktop\Snagit`. The scheduled task waits for captures to stop changing, then moves `.mp4` files to `Videos` and `.snagx` files to `Screenshots` without overwriting existing files. Transcripts are stored in `Videos\Transcripts`. Matching transcripts from the old top-level `Transcripts` folder are moved there as well. New timestamp-only recordings get a local Qwen4 title after transcription.

By default, recordings that were already present at setup are organized but not transcribed automatically. To also include them, run `python main.py snagit --queue-existing`. This opts the folder in across watcher restarts and Windows sign-ins, without starting a second transcription process.

If the PC shuts down mid-transcription, the watcher restarts the unfinished video from the beginning at the next sign-in. Completed transcripts are reused. Temporary outputs are never treated as complete. The task catches up on eligible recordings and retries failures after five minutes. A video without speech is not retried: the watcher leaves a `.cohere.no-speech` file in `Transcripts`. Delete that file and restart the task, or use `--file`, to try it again. Logs go to `%LOCALAPPDATA%\VideoTranscriptor\snagit-tray.log`. To stop it and remove the sign-in task, run `python main.py snagit --remove-startup`.

For manual use, run `python main.py` and choose **4** for the latest video or **5** to watch for new videos until `Ctrl+C`. The launcher uses the project's `.venv-cohere` environment if present, or reuses the existing Windows benchmark runtime and checkpoint under `%LOCALAPPDATA%\VideoTranscriptor\model-benchmark`. Otherwise it uses the current Python environment, which needs the Cohere setup above.

```powershell
python main.py snagit
python main.py snagit --watch --folder "D:\Recordings"
python main.py snagit --file "$env:USERPROFILE\Desktop\Snagit\2026-12-10_10-43-03.mp4"
```

Use `--file` to process a specific existing recording and `--language` if the recording is not in English.

### Local Qwen4 titles (Windows default)

The tray task and manual Snagit commands use Qwen4 after the Cohere subprocess exits. The watcher titles only newly transcribed timestamp-only recordings and pending retries, not archived transcripts. `--file` can explicitly title an existing timestamp-only recording. Use `--no-title` on manual runs to preserve the original name.

Install WSL with the `Ubuntu` distribution, Python 3.10+, NVIDIA CUDA support and Windows `nvidia-smi`. In the default Ubuntu user's home directory, install these files outside Git:

- `~/.cache/snagit-qwen4/llama-b13411/`: [llama.cpp b13411](https://github.com/ggml-org/llama.cpp/releases/tag/b13411) Linux CUDA `llama-server` and shared libraries.
- `~/.cache/snagit-qwen4/`: both [Qwen4-35B-A3B UD-Q4_K_M shards](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/3260a77d6f04ad2a5b227b1915b6a1d148140fad/UD-Q4_K_M), without an extra subdirectory.

The fixed profile uses 16,384 context tokens, 1,024 MiB expert cache, 8/16 threads and a 2,048-token microbatch. With less than 4,900 MiB free on GPU 0 or a model failure, the scheduled watcher keeps the transcript and `.cohere.title-pending` marker for retry. No text is sent to a remote service. The model is unloaded after each request.

For standalone JSON output from Ubuntu, run `python3 voicekit/text/qwen4.py < transcript.txt`. Add `--summary` for a full-text three-point summary within the context limit. The watcher requests only a title and samples up to 12,000 characters.

### Optional Ollama override for manual runs

Start Ollama with a local model already installed. To disable Ollama's cloud features, set `$env:OLLAMA_NO_CLOUD = '1'` in the PowerShell where you start `ollama serve`.

```powershell
python main.py snagit --title-model qwen3.5:4b
python main.py snagit --watch --title-model qwen3.5:4b
```

To select Ollama from menu options **4** and **5**, set `$env:SNAGIT_TITLE_MODEL = 'qwen3.5:4b'` in the PowerShell where you launch `main.py`. This override sends an excerpt to Ollama at `127.0.0.1:11434` after Cohere exits.

Both providers **rename** timestamp-only recordings and their transcripts, for example `2026-12-10_10-43-03 - Grid Testing and Patching.mp4`. They keep the original date and time, leave already-titled recordings alone, and retain the transcript if title generation fails.

## Tests

Run `python -m unittest discover -s tests` from the repository root.