"""Starts Japan Flight Finder: background searcher + local page + tray icon."""
from __future__ import annotations

import argparse
import logging
import sys
import threading
import webbrowser
from logging.handlers import RotatingFileHandler

from japanflights import autostart
from japanflights.config import default_settings
from japanflights.engine import Engine
from japanflights.paths import data_dir
from japanflights.server import make_server, ping
from japanflights.store import Store

PORT = 47321
log = logging.getLogger("japanflights")


def _setup_logging():
    d = data_dir()
    d.mkdir(parents=True, exist_ok=True)
    h = RotatingFileHandler(d / "app.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[h])


def seed_default_search(store: Store):
    """First launch: start with her trip already filled in, so she only has to press Start."""
    if store.current_search() is None:
        store.save_settings(default_settings())


def _tray_image():
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, 62, 62), radius=14, fill=(255, 255, 255, 255), outline=(220, 210, 200, 255))
    d.ellipse((16, 16, 48, 48), fill=(200, 16, 46, 255))
    return img


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--background", action="store_true", help="don't open the page (used at login)")
    ap.add_argument("--no-tray", action="store_true")
    ap.add_argument("--port", type=int, default=PORT)
    args, _ = ap.parse_known_args(argv)
    _setup_logging()

    # Already running? Just show it.
    if ping(args.port):
        if not args.background:
            webbrowser.open(f"http://127.0.0.1:{args.port}/")
        return

    tray = {"icon": None}

    def notify(title, message):
        log.info("notify: %s %s", title, message)
        try:
            if sys.platform == "darwin":
                autostart.notify_macos(title, message)
            elif tray["icon"] is not None:
                tray["icon"].notify(message, title)
        except Exception:
            log.exception("notification failed")

    store = Store(data_dir() / "tracker.sqlite")
    seed_default_search(store)
    engine = Engine(store, notify=notify)
    try:
        server = make_server(engine, store, args.port, autostart=autostart)
    except OSError:
        log.warning("port %s busy, using a random one", args.port)
        server = make_server(engine, store, 0, autostart=autostart)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/"
    threading.Thread(target=server.serve_forever, name="web", daemon=True).start()
    log.info("started on %s", url)

    if not store.get_state("autostart_initialised"):
        autostart.enable()
        store.set_state("autostart_initialised", True)
    elif autostart.is_enabled():
        autostart.enable()  # refresh the path in case the app was moved

    if store.get_state("running") and store.current_search():
        engine.start()
    if not args.background:
        webbrowser.open(url)

    done = threading.Event()

    def quit_app(icon=None, item=None):
        engine.stop(remember=False)  # remember it was running, so it resumes next time
        server.shutdown()
        done.set()
        if icon:
            icon.stop()

    if args.no_tray:
        try:
            done.wait()
        except KeyboardInterrupt:
            quit_app()
        return

    try:
        import pystray
    except Exception:
        log.exception("tray unavailable; running without it")
        done.wait()
        return

    def toggle(icon, item):
        engine.stop() if engine.is_running else (store.current_search() and engine.start())

    icon = pystray.Icon(
        "JapanFlightFinder", _tray_image(), "Japan Flight Finder",
        menu=pystray.Menu(
            pystray.MenuItem("Open Japan Flight Finder", lambda i, it: webbrowser.open(url), default=True),
            pystray.MenuItem(lambda it: "Pause searching" if engine.is_running else "Start searching", toggle),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit (stop searching)", quit_app),
        ))
    tray["icon"] = icon
    icon.run()


if __name__ == "__main__":
    main()
