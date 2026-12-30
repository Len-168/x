"""
MB Provision Agent (MVP) — runs on the client computer.
- Registers with the server, then polls every few seconds for jobs.
- Only runs tasks listed in tasks.py (allowlist). Never runs a command sent by the server.
- Standard library only, so it builds into one small .exe with PyInstaller.

Layout:
  agent.py      entry point + main loop
  tasks.py      task allowlist (task name -> function)
  core/         config, logger, system (shell helpers), machine info, server API
  services/     one file per installable app (subclass WingetService)

Config: agent_config.json next to agent.py / agent.exe, e.g.
  {"server": "http://192.168.1.10:8000", "token": "change-me-secret-token"}
Or command line:  agent.exe --server http://192.168.1.10:8000 --token xxx
Test without installing anything:  set MB_DRY_RUN=1
"""
import argparse
import time
import urllib.error

from core.api import Api
from core.config import AGENT_VERSION, POLL_SECONDS, load_config
from core.logger import log
from core.machine import machine_info
from core.system import DRY_RUN
from tasks import TASKS


def run_job(api: Api, job: dict, hostname: str):
    task = job["task"]
    fn = TASKS.get(task)
    log(f"Job {job['id'][:8]}: {task}")
    if not fn:
        ok, out = False, f"Unknown task '{task}' — not in this agent's allowlist."
    else:
        api.report(job["id"], "running", f"Started {task} on {hostname}\n")
        try:
            ok, out = fn()
        except Exception as e:  # keep agent alive whatever happens
            ok, out = False, f"Agent error: {e!r}"
    api.report(job["id"], "success" if ok else "failed", out)
    log(f"Job {job['id'][:8]}: {'SUCCESS' if ok else 'FAILED'}")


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
                client_id = api.register(info)
                log(f"Registered as {client_id}")

            job = api.poll(client_id)
            if job:
                run_job(api, job, info["hostname"])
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
