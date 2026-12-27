from contextlib import contextmanager
import io
import os
from pathlib import Path
import sys
import time


def try_reserve_gpu():
    """Return an open handle that holds the GPU until closed, or None if another process has it."""
    if os.name != 'nt':
        return io.BytesIO()
    import msvcrt

    path = Path(os.environ['LOCALAPPDATA']) / 'VideoTranscriptor' / 'gpu.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open('a+b')
    try:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        handle.close()
        return None
    return handle


@contextmanager
def reserved_gpu():
    handle = try_reserve_gpu()
    if handle is None:
        print('Waiting for the GPU: dictation or another transcription is using it.', file=sys.stderr, flush=True)
        while (handle := try_reserve_gpu()) is None:
            time.sleep(2)
    with handle:
        yield
    # Gives waiting dictation a chance to go before the next recording.
    time.sleep(0.5)
