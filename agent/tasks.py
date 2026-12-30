"""Task allowlist: the only things the server can ask this agent to do.
Keep names in sync with ALLOWED_TASKS in server/main.py.
"""
from services import TelegramService

TASKS = {
    "install_telegram": TelegramService().install,
}
