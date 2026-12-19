"""The language model's prompts, one file per task.

Each task the model does has its own file here, named after the task:

* `refinement.md`        cleans the speech-recognition transcript of an answer.
* `answer_generation.md` answers the user's question from the retrieved records.

`load_prompt(task)` reads a task's prompt; the business module of that task
decides when to send it.
"""

from functools import cache
from pathlib import Path

_PROMPTS_DIR = Path(__file__).parent


@cache
def load_prompt(task: str) -> str:
    """The prompt of the task, from `<task>.md` in this folder."""
    path = _PROMPTS_DIR / f"{task}.md"
    if not path.is_file():
        raise FileNotFoundError(f"No prompt for the task {task!r}: {path}")
    return path.read_text(encoding="utf-8").strip() + "\n"
