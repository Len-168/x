"""App services the agent can install. One file per app; subclass WingetService."""
from services.base import WingetService
from services.telegram import TelegramService

__all__ = ["WingetService", "TelegramService"]
