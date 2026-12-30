"""
MB Provision Server (MVP)
- Agents register and poll this server over the local network.
- Dashboard (/) shows connected computers in a data table and lets you queue tasks.
- Only tasks listed in ALLOWED_TASKS can be queued. The server never sends free shell commands.

Run:  uvicorn main:app --host 0.0.0.0 --port 8000
"""
import hashlib
import os
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

BASE = Path(__file__).parent
DB_PATH = BASE / "provision.db"
PACKAGES_DIR = BASE / "packages"  # installers agents can download: packages/<app>/<file>.exe|.msi
PACKAGES_DIR.mkdir(exist_ok=True)
AGENT_TOKEN = os.environ.get("MB_AGENT_TOKEN", "change-me-secret-token")
ONLINE_SECONDS = 15  # agent polls every ~3s; older than this = offline

# Tasks the dashboard is allowed to queue. Agent has its own matching allowlist.
ALLOWED_TASKS = {
    "install_telegram": "Install Telegram (winget, internet)",
    "install_telegram_server": "Install Telegram (file from server)",
}
# Tasks that need an installer file from PACKAGES_DIR/<app>/
TASK_PACKAGES = {
    "install_telegram_server": "telegram",
}

app = FastAPI(title="MB Provision Server")


# ---------- database ----------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with closing(db()) as c, c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS clients (
                id TEXT PRIMARY KEY,
                hostname TEXT, ip TEXT, model TEXT, serial TEXT,
                os TEXT, agent_version TEXT,
                first_seen REAL, last_seen REAL
            );
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                client_id TEXT, task TEXT,
                status TEXT,            -- pending | running | success | failed
                log TEXT DEFAULT '',
                created REAL, updated REAL
            );
            """
        )


init_db()


def check_token(token: Optional[str]):
    if token != AGENT_TOKEN:
        raise HTTPException(status_code=401, detail="bad token")


# ---------- packages (installer files) ----------
_sha_cache: dict = {}


def find_package(app: str) -> Optional[Path]:
    """Newest .exe/.msi in packages/<app>/, or None."""
    folder = PACKAGES_DIR / app
    files = [f for f in folder.glob("*") if f.is_file() and f.suffix.lower() in (".exe", ".msi")] \
        if folder.is_dir() else []
    return max(files, key=lambda f: f.stat().st_mtime) if files else None


def sha256_of(path: Path) -> str:
    key = (str(path), path.stat().st_mtime, path.stat().st_size)
    if key not in _sha_cache:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        _sha_cache[key] = h.hexdigest()
    return _sha_cache[key]


# ---------- agent API ----------
class RegisterIn(BaseModel):
    hostname: str
    model: str = ""
    serial: str = ""
    os: str = ""
    agent_version: str = ""


class PollIn(BaseModel):
    client_id: str


class ResultIn(BaseModel):
    job_id: str
    status: str  # running | success | failed
    log: str = ""


@app.post("/api/agent/register")
def register(body: RegisterIn, request: Request, x_token: Optional[str] = Header(None)):
    check_token(x_token)
    ip = request.client.host if request.client else ""
    now = time.time()
    # same serial (or hostname if no serial) = same machine
    key = body.serial.strip() or body.hostname.strip()
    client_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, key))
    with closing(db()) as c, c:
        c.execute(
            """INSERT INTO clients (id, hostname, ip, model, serial, os, agent_version, first_seen, last_seen)
               VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET hostname=excluded.hostname, ip=excluded.ip,
                 model=excluded.model, os=excluded.os, agent_version=excluded.agent_version,
                 last_seen=excluded.last_seen""",
            (client_id, body.hostname, ip, body.model, body.serial, body.os,
             body.agent_version, now, now),
        )
    return {"client_id": client_id}


@app.post("/api/agent/poll")
def poll(body: PollIn, request: Request, x_token: Optional[str] = Header(None)):
    check_token(x_token)
    ip = request.client.host if request.client else ""
    now = time.time()
    with closing(db()) as c, c:
        cur = c.execute("UPDATE clients SET last_seen=?, ip=? WHERE id=?", (now, ip, body.client_id))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="unknown client, register again")
        job = c.execute(
            "SELECT * FROM jobs WHERE client_id=? AND status='pending' ORDER BY created LIMIT 1",
            (body.client_id,),
        ).fetchone()
        if not job:
            return {"job": None}
        c.execute("UPDATE jobs SET status='running', updated=? WHERE id=?", (now, job["id"]))
    return {"job": {"id": job["id"], "task": job["task"]}}


@app.post("/api/agent/result")
def result(body: ResultIn, x_token: Optional[str] = Header(None)):
    check_token(x_token)
    if body.status not in ("running", "success", "failed"):
        raise HTTPException(status_code=400, detail="bad status")
    with closing(db()) as c, c:
        c.execute(
            "UPDATE jobs SET status=?, log=log || ?, updated=? WHERE id=?",
            (body.status, body.log[-20000:], time.time(), body.job_id),
        )
    return {"ok": True}


@app.get("/api/agent/packages/{app_name}")
def download_package(app_name: str, x_token: Optional[str] = Header(None)):
    check_token(x_token)
    if app_name not in TASK_PACKAGES.values():  # only known apps, no path tricks
        raise HTTPException(status_code=404, detail="unknown package")
    f = find_package(app_name)
    if not f:
        raise HTTPException(status_code=404, detail=f"no installer in packages/{app_name}/")
    return FileResponse(f, filename=f.name, headers={"X-Filename": f.name, "X-SHA256": sha256_of(f)})


# ---------- dashboard API ----------
class JobIn(BaseModel):
    client_ids: list[str]
    task: str


@app.get("/api/tasks")
def tasks():
    out = []
    for k, v in ALLOWED_TASKS.items():
        app_name = TASK_PACKAGES.get(k)
        f = find_package(app_name) if app_name else None
        out.append({"id": k, "label": v, "available": not app_name or f is not None,
                    "file": f.name if f else None})
    return out


@app.get("/api/clients")
def clients():
    now = time.time()
    with closing(db()) as c:
        rows = c.execute("SELECT * FROM clients ORDER BY last_seen DESC").fetchall()
        out = []
        for r in rows:
            last = c.execute(
                "SELECT task, status, updated FROM jobs WHERE client_id=? ORDER BY created DESC LIMIT 1",
                (r["id"],),
            ).fetchone()
            out.append({
                **dict(r),
                "online": (now - (r["last_seen"] or 0)) < ONLINE_SECONDS,
                "last_job": dict(last) if last else None,
            })
    return out


@app.post("/api/jobs")
def create_jobs(body: JobIn):
    if body.task not in ALLOWED_TASKS:
        raise HTTPException(status_code=400, detail="task not allowed")
    app_name = TASK_PACKAGES.get(body.task)
    if app_name and not find_package(app_name):
        raise HTTPException(status_code=400,
                            detail=f"No installer on server. Put the .exe in server/packages/{app_name}/")
    now = time.time()
    ids = []
    with closing(db()) as c, c:
        for cid in body.client_ids:
            # skip if same task already waiting/running on this client
            busy = c.execute(
                "SELECT 1 FROM jobs WHERE client_id=? AND task=? AND status IN ('pending','running')",
                (cid, body.task),
            ).fetchone()
            if busy:
                continue
            jid = str(uuid.uuid4())
            c.execute(
                "INSERT INTO jobs (id, client_id, task, status, created, updated) VALUES (?,?,?,?,?,?)",
                (jid, cid, body.task, "pending", now, now),
            )
            ids.append(jid)
    return {"created": ids}


@app.get("/api/clients/{client_id}/jobs")
def client_jobs(client_id: str):
    with closing(db()) as c:
        rows = c.execute(
            "SELECT * FROM jobs WHERE client_id=? ORDER BY created DESC LIMIT 20", (client_id,)
        ).fetchall()
    return [dict(r) for r in rows]


@app.delete("/api/clients/{client_id}")
def delete_client(client_id: str):
    with closing(db()) as c, c:
        c.execute("DELETE FROM jobs WHERE client_id=?", (client_id,))
        c.execute("DELETE FROM clients WHERE id=?", (client_id,))
    return {"ok": True}


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")
