"""HTTP client for the MB Provision server."""
import hashlib
import json
import urllib.request
from pathlib import Path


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

    def download(self, path: str, dest_dir: Path) -> "tuple[Path, str]":
        """Download a file into dest_dir. Checks the server's SHA-256. Returns (file, sha256)."""
        req = urllib.request.Request(self.server + path, headers={"X-Token": self.token})
        with urllib.request.urlopen(req, timeout=30) as r:
            name = Path(r.headers.get("X-Filename") or "installer.exe").name  # no path parts
            expected = (r.headers.get("X-SHA256") or "").lower()
            dest = Path(dest_dir) / name
            h = hashlib.sha256()
            with open(dest, "wb") as f:
                for chunk in iter(lambda: r.read(1024 * 1024), b""):
                    f.write(chunk)
                    h.update(chunk)
        sha = h.hexdigest()
        if expected and sha != expected:
            dest.unlink(missing_ok=True)
            raise ValueError(f"checksum mismatch for {name} (got {sha[:12]}…, expected {expected[:12]}…)")
        return dest, sha

    def register(self, info: dict) -> str:
        return self.post("/api/agent/register", info)["client_id"]

    def poll(self, client_id: str):
        return self.post("/api/agent/poll", {"client_id": client_id}).get("job")

    def report(self, job_id: str, status: str, log: str):
        self.post("/api/agent/result", {"job_id": job_id, "status": status, "log": log})
