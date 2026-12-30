"""Task allowlist: the only things the server can ask this agent to do.
Each task is a function taking the server Api and returning (ok, log).
Keep names in sync with ALLOWED_TASKS in server/main.py.
"""
from services import TelegramService

telegram = TelegramService()

TASKS = {
    "install_telegram": lambda api: telegram.install(),        # winget, internet
    "install_telegram_server": telegram.install_from_server,  # file from server
}
