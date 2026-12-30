"""Paths and agent_config.json loading."""
import json
import sys
from pathlib import Path

AGENT_VERSION = "0.1.0"
POLL_SECONDS = 3
DEFAULT_SERVER = "http://127.0.0.1:8000"
DEFAULT_TOKEN = "change-me-secret-token"


def app_dir() -> Path:
    # folder of the .exe when frozen by PyInstaller, else the agent/ folder
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def load_config(args) -> "tuple[str, str]":
    cfg = {}
    f = app_dir() / "agent_config.json"
    if f.exists():
        cfg = json.loads(f.read_text(encoding="utf-8"))
    server = args.server or cfg.get("server") or DEFAULT_SERVER
    token = args.token or cfg.get("token") or DEFAULT_TOKEN
    return server, token
