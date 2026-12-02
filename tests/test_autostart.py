import plistlib
import sys

from japanflights import autostart
from japanflights.paths import data_dir


def test_command_has_background_flag():
    cmd = autostart.command()
    assert cmd[-1] == "--background"


def test_frozen_command_is_just_the_exe(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "/Applications/JapanFlightFinder.app/Contents/MacOS/JapanFlightFinder")
    assert autostart.command() == [sys.executable, "--background"]


def test_macos_plist():
    plist = plistlib.loads(autostart.macos_plist(["/x/JapanFlightFinder", "--background"]))
    assert plist["RunAtLoad"] is True
    assert plist["ProgramArguments"] == ["/x/JapanFlightFinder", "--background"]
    assert plist["Label"] == autostart.LABEL


def test_windows_command_quotes_spaces():
    assert autostart.windows_command([r"C:\Program Files\J F\app.exe", "--background"]) == \
        r'"C:\Program Files\J F\app.exe" --background'


def test_data_dir_named():
    assert data_dir().name == "JapanFlightTracker"
