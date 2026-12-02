# PyInstaller recipe. Build with:  pyinstaller japanflights.spec
import sys
from PyInstaller.utils.hooks import collect_submodules

NAME = "Japan Flight Finder"
hidden = collect_submodules("pystray") + collect_submodules("fast_flights")

a = Analysis(
    ["run_app.py"],
    datas=[("japanflights/web", "japanflights/web")],
    hiddenimports=hidden,
    excludes=["playwright", "tkinter"],
)
pyz = PYZ(a.pure)

if sys.platform == "darwin":
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=NAME, console=False,
              icon="packaging/icon.icns")
    coll = COLLECT(exe, a.binaries, a.datas, name=NAME)
    app = BUNDLE(
        coll, name=f"{NAME}.app", icon="packaging/icon.icns",
        bundle_identifier="com.japanflights.tracker",
        info_plist={"LSUIElement": True, "CFBundleShortVersionString": "1.0.0"},
    )
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=NAME, console=False,
              icon="packaging/icon.ico" if sys.platform == "win32" else None)
