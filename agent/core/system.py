"""Shell helpers: run commands and PowerShell on the client computer."""
import os
import platform
import subprocess

DRY_RUN = os.environ.get("MB_DRY_RUN") == "1"
IS_WINDOWS = platform.system() == "Windows"
# Hide console windows of child processes on Windows
NO_WINDOW = 0x08000000 if IS_WINDOWS else 0


def run(cmd: list, timeout: int = 60) -> "tuple[int, str]":
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
        out = (p.stdout + p.stderr).decode("utf-8", errors="replace")
        return p.returncode, out.strip()
    except FileNotFoundError:
        return 127, f"command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"timeout after {timeout}s: {' '.join(cmd)}"


def powershell(expr: str) -> str:
    code, out = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", expr], timeout=30)
    return out if code == 0 else ""
