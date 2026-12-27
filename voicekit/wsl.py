"""Run the Linux parts from Windows and the Windows parts from WSL."""
from pathlib import Path
import platform
import subprocess
import sys


WSL = ['wsl.exe', '-d', 'Ubuntu']


def in_wsl():
    return sys.platform == 'linux' and 'microsoft' in platform.release().lower()


def wsl_path(path):
    return subprocess.check_output([*WSL, '--exec', 'wslpath', '-u', str(Path(path).resolve())],
                                   encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW).strip()


def windows_path(path):
    # wslpath -w rejects files that do not exist yet, so only the folder is converted.
    path = Path(path).resolve()
    folder = subprocess.check_output(['wslpath', '-w', str(path.parent)], encoding='utf-8').strip()
    return folder.rstrip('\\') + '\\' + path.name
