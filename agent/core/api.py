"""HTTP client for the MB Provision server."""
import json
import urllib.request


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

    def register(self, info: dict) -> str:
        return self.post("/api/agent/register", info)["client_id"]

    def poll(self, client_id: str):
        return self.post("/api/agent/poll", {"client_id": client_id}).get("job")

    def report(self, job_id: str, status: str, log: str):
        self.post("/api/agent/result", {"job_id": job_id, "status": status, "log": log})
