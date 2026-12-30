"""Hardware/OS info sent to the server when the agent registers."""
import platform
import socket

from core.config import AGENT_VERSION
from core.system import IS_WINDOWS, powershell

# factory serials like "To be filled by O.E.M." are useless
JUNK_SERIALS = ("", "to be filled by o.e.m.", "default string", "system serial number", "0")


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
    if info["serial"].lower() in JUNK_SERIALS:
        info["serial"] = ""  # server falls back to hostname
    return info
