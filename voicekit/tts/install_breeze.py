"""Build Breeze-TTS-2.cpp and prepare its English and Spanish models. Runs on Linux or WSL."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

from ..config import BREEZE_HOME
from .breeze import MODELS


SOURCE = 'https://github.com/HoppouAI/Breeze-TTS-2.cpp'
SOURCE_COMMIT = '155e60818433ea6322367aff8f8436ba790f6fbe'
HUGGING_FACE = 'https://huggingface.co'
ENGLISH = 'HoppouAI/Breeze-TTS-2.cpp/resolve/e4fae6493ffb8bbeacc402d1b36f18dfa18fc8d5'
SPANISH = 'cekal/hlas-1/resolve/449d75534c9dbb4cb7f91d9d0592a4257347823d'
SPANISH_FILES = (
    'config.json', 'tokenizer.json', 'tokenizer_config.json', 'model.safetensors.index.json',
    'audio_tokenizer/config.json', 'audio_tokenizer/model.safetensors',
    'model-00001-of-00002.safetensors', 'model-00002-of-00002.safetensors',
)
MICROMAMBA = 'https://micro.mamba.pm/api/micromamba/linux-64/latest'
RUNTIME = ('libcudart.so.12', 'libcublas.so.12', 'libcublasLt.so.12', 'libstdc++.so.6', 'libgcc_s.so.1', 'libgomp.so.1')
FREE_GB = 40


def run(*command, **options):
    subprocess.run([str(part) for part in command], check=True, **options)


def download(url, path):
    if path.is_file():
        return
    print(f'Downloading {path.name}...', flush=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + '.part')
    run('curl', '-fL', '--progress-bar', '--retry', '5', '-C', '-', '-o', partial, url)
    partial.rename(path)


def gpu_architecture():
    result = subprocess.run(['nvidia-smi', '--id=0', '--query-gpu=compute_cap', '--format=csv,noheader'],
                            capture_output=True, text=True, check=True)
    return result.stdout.strip().replace('.', '')


def install_tools(work, architecture):
    tools = work / 'tools'
    if (tools / '.ready').is_file():
        return tools
    print('Installing the CUDA compiler in a temporary folder...', flush=True)
    archive = work / 'micromamba.tar.bz2'
    download(MICROMAMBA, archive)
    with tarfile.open(archive) as package, open(work / 'micromamba', 'wb') as target:
        shutil.copyfileobj(package.extractfile('bin/micromamba'), target)
    (work / 'micromamba').chmod(0o755)
    # CUDA 12.4 does not know the RTX 50 series (architecture 120).
    cuda = '12.8' if int(architecture) >= 100 else '12.4'
    packages = ('cuda-nvcc-tools', 'cuda-nvcc-impl', 'cuda-cudart-dev', 'cuda-cudart-static', 'cuda-driver-dev',
                'libcublas-dev')
    run(work / 'micromamba', 'create', '-y', '-q', '-p', tools, '-c', 'conda-forge', '--override-channels',
        *(f'{package}={cuda}' for package in packages), 'libcufft-dev', 'python=3.12', 'numpy', 'gguf',
        env=dict(os.environ, MAMBA_ROOT_PREFIX=str(work / 'mamba')))
    (tools / '.ready').touch()
    return tools


def build(work, tools, architecture):
    source, output = work / 'source', work / 'build'
    if not (source / '.git').is_dir():
        run('git', 'clone', '-q', '--no-checkout', SOURCE, source)
    run('git', '-C', source, 'checkout', '-q', SOURCE_COMMIT)
    run('git', '-C', source, 'submodule', 'update', '-q', '--init', '--depth', '1', 'third_party/ggml')
    print('Compiling...', flush=True)
    environment = dict(os.environ, PATH=f'{tools / "bin"}:{os.environ["PATH"]}')
    run('cmake', '-S', source, '-B', output, '-DCMAKE_BUILD_TYPE=Release', '-DBREEZE_CUDA=ON', '-DBREEZE_VULKAN=OFF',
        '-DBREEZE_BUILD_SERVER=OFF', '-DBREEZE_BUILD_SHARED=OFF', '-DBREEZE_MP3=OFF', f'-DCUDAToolkit_ROOT={tools}',
        f'-DCMAKE_CUDA_COMPILER={tools / "bin/nvcc"}', '-DCMAKE_CUDA_HOST_COMPILER=/usr/bin/g++',
        f'-DCMAKE_CUDA_ARCHITECTURES={architecture}', env=environment)
    run('cmake', '--build', output, '-j', os.cpu_count() or 4, env=environment)
    return output


def install_engine(tools, output):
    for folder in ('bin', 'lib'):
        (BREEZE_HOME / folder).mkdir(parents=True, exist_ok=True)
    for library in (output / 'third_party/ggml/src').rglob('libggml*.so.0'):
        shutil.copy(library, BREEZE_HOME / 'lib')
    for name in RUNTIME:
        shutil.copy(tools / 'lib' / name, BREEZE_HOME / 'lib')
    # Copied last: its presence means that the engine is complete.
    shutil.copy(output / 'breeze-cli', BREEZE_HOME / 'bin')


def install_spanish(work, tools, output, target):
    original, full = work / 'hlas-1', work / 'hlas-1-f16.gguf'
    for name in SPANISH_FILES:
        download(f'{HUGGING_FACE}/{SPANISH}/{name}', original / name)
    print('Converting the Spanish model...', flush=True)
    run(tools / 'bin/python', work / 'source/scripts/convert_hf_to_gguf.py', original, '-o', full)
    small = work / target.name
    run(output / 'breeze-quantize', full, small, 'q8_0',
        env=dict(os.environ, LD_LIBRARY_PATH=f'{tools / "lib"}:/usr/lib/wsl/lib'))
    shutil.move(small, target)


def install():
    missing = [name for name in ('git', 'curl', 'cmake', 'g++') if not shutil.which(name)]
    if missing:
        raise RuntimeError(f'Missing: {", ".join(missing)}. Run: sudo apt install git curl cmake g++')
    if not shutil.which('nvidia-smi'):
        raise RuntimeError('No NVIDIA GPU was found. Install its driver (on Windows for WSL)')
    english, spanish = (BREEZE_HOME / 'models' / MODELS[language] for language in ('en', 'es'))
    has_engine = (BREEZE_HOME / 'bin/breeze-cli').is_file()
    if not has_engine or not spanish.is_file():
        BREEZE_HOME.mkdir(parents=True, exist_ok=True)
        work = BREEZE_HOME / 'install'
        if not work.is_dir() and shutil.disk_usage(BREEZE_HOME).free < FREE_GB * 1e9:
            raise RuntimeError(f'The installation needs {FREE_GB} GB of free disk space')
        work.mkdir(exist_ok=True)
        architecture = gpu_architecture()
        tools = install_tools(work, architecture)
        output = build(work, tools, architecture)
        if not has_engine:
            install_engine(tools, output)
        spanish.parent.mkdir(exist_ok=True)
        if not spanish.is_file():
            install_spanish(work, tools, output, spanish)
        shutil.rmtree(work)
    download(f'{HUGGING_FACE}/{ENGLISH}/{english.name}', english)
    print(f'Local voices ready in {BREEZE_HOME}')


def main(args):
    parser = argparse.ArgumentParser(prog='voicekit install-voices', description='Install the local voices. '
                                     'If it is interrupted, run it again to continue.')
    parser.parse_args(args)
    try:
        install()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f'{parser.prog}: {error}\n')
