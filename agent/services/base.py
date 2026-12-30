"""Base class for apps installed through winget."""
import time
from typing import Optional

from core.system import DRY_RUN, IS_WINDOWS, run

WINGET_MISSING = ("winget not found. Install 'App Installer' from Microsoft Store, "
                  "or update Windows, then try again.")


class WingetService:
    """An app installed through winget. Subclass and set name + package_id."""
    name = ""
    package_id = ""
    install_timeout = 900

    def is_installed(self) -> "tuple[Optional[bool], str]":
        """True/False, or None if winget is missing. Second value is winget's output."""
        code, out = run(["winget", "list", "--id", self.package_id, "-e",
                         "--accept-source-agreements"], timeout=120)
        if code == 127:
            return None, WINGET_MISSING
        return code == 0 and self.package_id.lower() in out.lower(), out

    def install(self) -> "tuple[bool, str]":
        if DRY_RUN:
            time.sleep(2)
            return True, f"[DRY RUN] would run: winget install --id {self.package_id} -e --silent"
        if not IS_WINDOWS:
            return False, "This task only works on Windows."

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
