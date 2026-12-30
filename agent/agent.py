"""
MB Provision Agent (MVP) — runs on the client computer.
- Registers with the server, then polls every few seconds for jobs.
- Only runs tasks that are in TASKS below (allowlist). Never runs a command sent by the server.
- Standard library only, so it builds into one small .exe with PyInstaller.

Config: agent_config.json next to agent.py / agent.exe, e.g.
  {"server": "http://192.168.1.10:8000", "token": "change-me-secret-token"}
Or command line:  agent.exe --server http://192.168.1.10:8000 --token xxx
Test without installing anything:  set MB_DRY_RUN=1
"""
import argparse
import json
import os
import platform
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

AGENT_VERSION = "0.1.0"
POLL_SECONDS = 3
DRY_RUN = os.environ.get("MB_DRY_RUN") == "1"
IS_WINDOWS = platform.system() == "Windows"
# Hide console windows of child processes on Windows
NO_WINDOW = 0x08000000 if IS_WINDOWS else 0


def app_dir() -> Path:
    # folder of the .exe when frozen by PyInstaller, else folder of this file
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent


def log(msg: str):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    try:
        with open(app_dir() / "agent.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


# ---------- machine info ----------
def run(cmd: list[str], timeout: int = 60) -> tuple[int, str]:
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


def machine_info() -> dict:
    info = {
        "hostname": socket.gethostname(),
        "model": "",
        "serial": "",
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "agent_version": AGENT_VERSION,
    }
    if IS_WINDOWS:
        maker = powershell("(Get-CimInstance Win32_ComputerSystem).Manufacturer")
        model = powershell("(Get-CimInstance Win32_ComputerSystem).Model")
        info["model"] = f"{maker} {model}".strip()
        info["serial"] = powershell("(Get-CimInstance Win32_BIOS).SerialNumber")
        caption = powershell("(Get-CimInstance Win32_OperatingSystem).Caption")
        if caption:
            info["os"] = caption
    # factory serials like "To be filled by O.E.M." are useless -> fall back to hostname
    if info["serial"].lower() in ("", "to be filled by o.e.m.", "default string", "system serial number", "0"):
        info["serial"] = ""
    return info


# ---------- tasks (allowlist) ----------
def task_install_telegram() -> tuple[bool, str]:
    pkg = "Telegram.TelegramDesktop"
    if DRY_RUN:
        time.sleep(2)
        return True, f"[DRY RUN] would run: winget install --id {pkg} -e --silent"
    if not IS_WINDOWS:
        return False, "This task only works on Windows."

    # already installed?
    code, out = run(["winget", "list", "--id", pkg, "-e", "--accept-source-agreements"], timeout=120)
    if code == 127:
        return False, ("winget not found. Install 'App Installer' from Microsoft Store, "
                       "or update Windows, then try again.")
    if code == 0 and pkg.lower() in out.lower():
        return True, "Telegram is already installed.\n" + out

    code, out = run([
        "winget", "install", "--id", pkg, "-e", "--silent",
        "--accept-package-agreements", "--accept-source-agreements",
    ], timeout=900)
    return code == 0, f"winget exit code {code}\n{out}"


TASKS = {
    "install_telegram": task_install_telegram,
}


# ---------- server API ----------
class Api:
    def __init__(self, server: str, token: str):
        self.server = server.rstrip("/")
        self.token = token

    def post(self, path: str, body: dict) -> dict:
        req = urllib.request.Request(
            self.server + path,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "X-Token": self.token},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode())


def load_config(args) -> tuple[str, str]:
    cfg = {}
    f = app_dir() / "agent_config.json"
    if f.exists():
        cfg = json.loads(f.read_text(encoding="utf-8"))
    server = args.server or cfg.get("server") or "http://127.0.0.1:8000"
    token = args.token or cfg.get("token") or "change-me-secret-token"
    return server, token


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server")
    ap.add_argument("--token")
    args = ap.parse_args()
    server, token = load_config(args)
    api = Api(server, token)
    info = machine_info()
    log(f"MB Agent {AGENT_VERSION} | {info['hostname']} | {info['model']} | server {server}"
        + (" | DRY RUN" if DRY_RUN else ""))

    client_id = None
    while True:
        try:
            if not client_id:
                client_id = api.post("/api/agent/register", info)["client_id"]
                log(f"Registered as {client_id}")

            job = api.post("/api/agent/poll", {"client_id": client_id}).get("job")
            if job:
                task = job["task"]
                fn = TASKS.get(task)
                log(f"Job {job['id'][:8]}: {task}")
                if not fn:
                    ok, out = False, f"Unknown task '{task}' — not in this agent's allowlist."
                else:
                    api.post("/api/agent/result", {"job_id": job["id"], "status": "running",
                                                   "log": f"Started {task} on {info['hostname']}\n"})
                    try:
                        ok, out = fn()
                    except Exception as e:  # keep agent alive whatever happens
                        ok, out = False, f"Agent error: {e!r}"
                api.post("/api/agent/result", {"job_id": job["id"],
                                               "status": "success" if ok else "failed", "log": out})
                log(f"Job {job['id'][:8]}: {'SUCCESS' if ok else 'FAILED'}")
                continue  # check for the next job right away

        except urllib.error.HTTPError as e:
            if e.code == 401:
                log("Server rejected token (401). Check token in agent_config.json.")
            elif e.code == 404:
                log("Server does not know this computer. Registering again.")
                client_id = None
            else:
                log(f"HTTP error {e.code}")
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            log(f"Cannot reach server {server}: {e}. Retrying…")
            time.sleep(5)

        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Agent stopped.")
