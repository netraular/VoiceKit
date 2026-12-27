"""Keep Cohere loaded and answer each length-prefixed PCM request on stdin with one JSON line."""
import json
import struct
import sys

import numpy as np

from .transcribe_cohere import DEFAULT_CUDA_BUDGET_MIB, load_model, transcribe_loaded


def main():
    requests, replies = sys.stdin.buffer, sys.stdout
    sys.stdout = sys.stderr

    def reply(**message):
        replies.write(json.dumps(message) + '\n')
        replies.flush()

    try:
        model, processor = load_model('CohereLabs/cohere-transcribe-2.0', DEFAULT_CUDA_BUDGET_MIB)
    except Exception as error:
        reply(error=str(error))
        return 1
    reply(ready=True)
    while len(header := requests.read(4)) == 4:
        size = struct.unpack('<I', header)[0]
        data = requests.read(size)
        if len(data) != size:
            break
        audio = np.frombuffer(data, dtype='<i2').astype(np.float32) / 32768
        try:
            text = transcribe_loaded(audio, model, processor, 'es', transcript_mode='clean')
            reply(text=' '.join(text.split()))
        except Exception as error:
            reply(error=str(error))
    return 0


if __name__ == '__main__':
    sys.exit(main())
