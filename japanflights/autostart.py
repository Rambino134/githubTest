"""Start the app (quietly, in the background) when she logs in to her computer."""
from __future__ import annotations

import logging
import plistlib
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)
LABEL = "com.japanflights.tracker"
WIN_VALUE = "JapanFlightTracker"
WIN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--background"]
    return [sys.executable, "-m", "japanflights.main", "--background"]


def supported() -> bool:
    """Only the installed app registers itself; running from source never does."""
    return bool(getattr(sys, "frozen", False)) and sys.platform in ("win32", "darwin")


def macos_plist(cmd: list[str]) -> bytes:
    return plistlib.dumps({"Label": LABEL, "ProgramArguments": cmd, "RunAtLoad": True,
                           "ProcessType": "Interactive"})


def windows_command(cmd: list[str]) -> str:
    return " ".join(f'"{c}"' if " " in c else c for c in cmd)


def _plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def enable():
    if not supported():
        return
    try:
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, WIN_VALUE, 0, winreg.REG_SZ, windows_command(command()))
        else:
            p = _plist_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(macos_plist(command()))
    except Exception:
        log.exception("could not turn on start-at-login")


def disable():
    if not supported():
        return
    try:
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                try:
                    winreg.DeleteValue(k, WIN_VALUE)
                except FileNotFoundError:
                    pass
        else:
            _plist_path().unlink(missing_ok=True)
    except Exception:
        log.exception("could not turn off start-at-login")


def is_enabled() -> bool:
    if not supported():
        return False
    try:
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_KEY) as k:
                winreg.QueryValueEx(k, WIN_VALUE)
            return True
        return _plist_path().exists()
    except OSError:
        return False


def notify_macos(title: str, message: str):
    esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
    subprocess.run(["osascript", "-e", f'display notification "{esc(message)}" with title "{esc(title)}"'],
                   check=False, timeout=10)
