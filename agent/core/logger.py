"""Print to console and append to agent.log next to the agent."""
import time

from core.config import app_dir


def log(msg: str):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    try:
        with open(app_dir() / "agent.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
