"""
MB Provision Server (MVP)
- Agents register and poll this server over the local network.
- Dashboard (/) shows connected computers in a data table and lets you queue tasks.
- Only tasks listed in ALLOWED_TASKS can be queued. The server never sends free shell commands.

Run:  uvicorn main:app --host 0.0.0.0 --port 8000
"""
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
AGENT_TOKEN = os.environ.get("MB_AGENT_TOKEN", "change-me-secret-token")
ONLINE_SECONDS = 15  # agent polls every ~3s; older than this = offline

# Tasks the dashboard is allowed to queue. Agent has its own matching allowlist.
ALLOWED_TASKS = {
    "install_telegram": "Install Telegram Desktop",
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


# ---------- dashboard API ----------
class JobIn(BaseModel):
    client_ids: list[str]
    task: str


@app.get("/api/tasks")
def tasks():
    return [{"id": k, "label": v} for k, v in ALLOWED_TASKS.items()]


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
