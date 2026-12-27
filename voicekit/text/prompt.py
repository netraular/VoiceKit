from pathlib import Path

from ..groq_client import GroqClient


MODEL = "openai/gpt-oss-120b"


def run_prompt(source, prompt, client=None):
    """Apply an instruction to a text file with Groq and return the Markdown answer."""
    source = Path(source)
    try:
        content = source.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        content = source.read_text(encoding="latin-1")
    completion = (client or GroqClient()).call(lambda groq: groq.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a helpful assistant. "
                    "Return the final answer in Markdown format."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Apply the following instruction to the provided file content.\n\n"
                    f"Instruction:\n{prompt}\n\n"
                    f"File name: {source.name}\n\n"
                    "File content:\n"
                    f"{content}"
                ),
            },
        ],
    ))
    answer = completion.choices[0].message.content or ""
    return answer if answer.strip() else "(No content returned by model.)"
