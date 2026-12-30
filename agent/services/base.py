"""Base class for installable apps.

Two ways to install:
  install()              winget, downloads from the internet
  install_from_server()  downloads the installer file from the MB Provision server (LAN)
"""
import shutil
import tempfile
import time
from pathlib import Path
from typing import Optional

from core.system import DRY_RUN, IS_WINDOWS, run

WINGET_MISSING = ("winget not found. Install 'App Installer' from Microsoft Store, "
                  "or update Windows, then try again.")


class AppService:
    """Subclass and set name, package_id (winget), server_package and silent_args."""
    name = ""
    package_id = ""          # winget id
    server_package = ""      # folder name in server/packages/
    silent_args: list = []   # silent switches for the .exe installer
    install_timeout = 900

    def is_installed(self) -> "tuple[Optional[bool], str]":
        """True/False, or None if winget is missing. Second value is winget's output."""
        code, out = run(["winget", "list", "--id", self.package_id, "-e",
                         "--accept-source-agreements"], timeout=120)
        if code == 127:
            return None, WINGET_MISSING
        return code == 0 and self.package_id.lower() in out.lower(), out

    def _precheck(self, action: str) -> "Optional[tuple[bool, str]]":
        """Common checks. Returns a final result, or None to go ahead."""
        if DRY_RUN:
            time.sleep(2)
            return True, f"[DRY RUN] would {action}"
        if not IS_WINDOWS:
            return False, "This task only works on Windows."
        return None

    # ---- source 1: winget (internet) ----
    def install(self) -> "tuple[bool, str]":
        done = self._precheck(f"run: winget install --id {self.package_id} -e --silent")
        if done:
            return done

        installed, out = self.is_installed()
        if installed is None:
            return False, out
        if installed:
            return True, f"{self.name} is already installed.\n{out}"

        code, out = run([
            "winget", "install", "--id", self.package_id, "-e", "--silent",
            "--accept-package-agreements", "--accept-source-agreements",
        ], timeout=self.install_timeout)
        return code == 0, f"winget exit code {code}\n{out}"

    # ---- source 2: installer file from the server (LAN) ----
    def install_from_server(self, api) -> "tuple[bool, str]":
        done = self._precheck(f"download packages/{self.server_package}/ from server and run it "
                              f"with {' '.join(self.silent_args)}")
        if done:
            return done

        # winget is only used to skip machines that already have the app;
        # without winget we just run the installer (it updates in place).
        installed, out = self.is_installed()
        if installed:
            return True, f"{self.name} is already installed.\n{out}"

        tmp = Path(tempfile.mkdtemp(prefix="mb-provision-"))
        try:
            try:
                path, sha = api.download(f"/api/agent/packages/{self.server_package}", tmp)
            except Exception as e:
                return False, f"Download from server failed: {e}"
            log = f"Downloaded {path.name} ({path.stat().st_size // 1024} KB, sha256 {sha[:12]}…)\n"

            if path.suffix.lower() == ".msi":
                cmd = ["msiexec", "/i", str(path), "/qn", "/norestart"]
            else:
                cmd = [str(path), *self.silent_args]
            code, out = run(cmd, timeout=self.install_timeout)
            return code == 0, f"{log}installer exit code {code}\n{out}"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
