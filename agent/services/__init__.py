"""App services the agent can install. One file per app; subclass AppService."""
from services.base import AppService
from services.telegram import TelegramService

__all__ = ["AppService", "TelegramService"]
