import os
import sys

from . import config  # loads .env


def get_api_keys():
    """Loads up to 3 Groq API keys from environment in priority order."""
    names = ("GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_API_KEY_3")
    return [(name, os.environ[name].strip()) for name in names if os.environ.get(name, "").strip()]


def is_rate_limit_error(error):
    """Best-effort detection for API rate limit errors (HTTP 429)."""
    status_code = getattr(error, "status_code", None)
    message = str(error).lower()
    return (
        status_code == 429
        or "error code: 429" in message
        or "rate_limit_exceeded" in message
        or ("rate limit" in message and "429" in message)
    )


class GroqClient:
    """Sends requests with the first key and moves to the next one when it is rate limited."""

    def __init__(self):
        self.keys = get_api_keys()
        if not self.keys:
            raise RuntimeError("No Groq API key found. Add GROQ_API_KEY (and optionally GROQ_API_KEY_2, "
                               f"GROQ_API_KEY_3) to {config.ROOT / '.env'} or to the environment.")

    def call(self, request):
        from groq import Groq

        while True:
            name, key = self.keys[0]
            try:
                return request(Groq(api_key=key))
            except Exception as error:
                if not is_rate_limit_error(error) or len(self.keys) == 1:
                    raise
                self.keys.pop(0)
                print(f"{name} is rate limited. Switching to {self.keys[0][0]}.", file=sys.stderr)
