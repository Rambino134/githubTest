# Japan Flight Price Tracker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A double-click desktop app that keeps searching Google Flights for the cheapest round trips to Japan inside a date range, keeps price history, and shows the best deals with booking links.

**Architecture:** One Python process: a background search thread, a SQLite store, and a tiny local web server (stdlib `http.server`) on `127.0.0.1:47321` that serves the UI page and a JSON API. The UI opens in her default browser; a tray icon (`pystray`) offers Open / Pause / Quit. Closing the browser tab changes nothing — the process keeps running. The fixed port doubles as the single-instance lock.

**Tech Stack:** Python 3.12, `fast-flights==3.1.0` (+ `typing_extensions`, which it forgets to declare), `pystray`, `Pillow`, pytest, PyInstaller via GitHub Actions (windows-latest, macos-latest).

**Spec:** `docs/superpowers/specs/2026-12-02-japan-flight-tracker-design.md`

**Deviation from spec (builder call):** UI is a browser page served locally instead of a `pywebview` window, because on macOS `pywebview` and `pystray` both require the main thread. What she sees is unchanged.

## Global Constraints
- Round trips only. Default destinations `HND`, `NRT`, `KIX`; default trip length 7–14 nights; 1 adult; economy; USD.
- Delay between queries: random 15–30 s. After 3 consecutive fetch failures, wait 10 min and say so in plain language.
- Nothing ever requires a terminal, config file or API key. All errors shown to her are plain English.
- Data lives in the per-user app data folder (`%APPDATA%\JapanFlightTracker`, `~/Library/Application Support/JapanFlightTracker`, else `~/.local/share/JapanFlightTracker`).
- Package name `japanflights`; entry point `japanflights/main.py`.

## Review Focus
1. Invalid form input (blank airports, lowercase/2-letter codes, return before departure, range shorter than min nights, past dates) → plain-English error, search not started. Tested in Task 1.
2. Google returns a block/consent page (parser blows up, not `FlightsNotFound`) → treated as a temporary failure, back-off, message in status; never crashes the thread. Tested in Tasks 2 and 4.
3. App opened twice (autostart + manual double-click) → second copy just opens the page of the first and exits. Tested in Task 5.
4. App restarted mid-pass → resumes where it left off (skips trips already checked this pass) instead of restarting the pass. Tested in Task 4.
5. She changes her search while one is running → old pass stops, new search starts fresh; deals/history shown are for the current search only. Tested in Tasks 3 and 4.

---

### Task 1: Search settings and trip generation
**Files:** Create `japanflights/__init__.py`, `japanflights/config.py`; Test `tests/test_config.py`
**Interfaces — Produces:**
- `@dataclass SearchSettings(origins: list[str], destinations: list[str], earliest_depart: date, latest_return: date, min_nights: int=7, max_nights: int=14, adults: int=1, cabin: str="economy", currency: str="USD", alert_price: int|None=None)` with `to_dict()` / `from_dict(d)` (dates as ISO strings).
- `validate(s, today: date) -> list[str]` — plain-English problems, empty if OK. Normalises codes to upper-case first (`s.origins` mutated to stripped upper).
- `@dataclass(frozen=True) Trip(origin, destination, depart: date, ret: date)` with `key -> str` = `"LAX-HND-2027-03-10-2027-03-20"`.
- `build_trips(s) -> list[Trip]` — every origin×destination×depart×nights with `ret <= latest_return`, ordered by depart, then nights, then origin, then destination.
- [ ] Tests: `test_build_trips_counts` (range 2027-03-01..03-10, nights 7–8, 1 origin, 2 dests → 2*(3+2)=10 trips, all ret ≤ 03-10); `test_validate_messages` (each Review-Focus-1 case yields exactly one message mentioning the field; `"lax "` normalises to `"LAX"`); `test_settings_roundtrip`.
- [ ] Implement, run `pytest tests/test_config.py`, commit.

### Task 2: Price source
**Files:** Create `japanflights/source.py`; Test `tests/test_source.py`
**Interfaces — Produces:**
- `@dataclass Offer(price: int, airline: str, stops: int, depart_time: str)` (`depart_time` like `"21:20"`).
- `class SourceError(Exception)` — temporary failure (network, block page, parse failure).
- `fetch_offers(trip: Trip, s: SearchSettings, get=fast_flights.get_flights) -> list[Offer]` — builds a round-trip `create_query` (two `FlightQuery` legs, `language="en-US"`, `currency=s.currency`, `Passengers(adults=s.adults)`), maps results: `airline=", ".join(f.airlines)`, `stops=len(f.flights)-1`. `FlightsNotFound` → `[]`; any other exception → `SourceError`.
- `booking_url(trip, s) -> str` — the same query's `.url()`.
- [ ] Tests with a fake `get`: mapping, `FlightsNotFound` → `[]`, `AttributeError` → `SourceError`; `booking_url` starts with `https://www.google.com/travel/flights/search?tfs=` and contains `curr=USD`.
- [ ] Implement, test, commit.

### Task 3: Store
**Files:** Create `japanflights/store.py`; Test `tests/test_store.py`
**Interfaces — Produces:** `class Store(path)` (thread-safe: one connection, `check_same_thread=False`, a lock):
- `save_settings(s) -> int` (new search id, becomes current) / `current_search() -> tuple[int, SearchSettings] | None`
- `get_state(key, default=None)` / `set_state(key, value)` (JSON values; keys used: `"running"`)
- `start_pass(search_id) -> int`, `finish_pass(pass_id)`, `open_pass(search_id) -> int | None` (latest unfinished)
- `checked_keys(pass_id) -> set[str]` (trip keys done this pass, including ones with no offers)
- `record(pass_id, trip, offers: list[Offer], checked_at: datetime)` — stores the trip check and its cheapest offer
- `best_deals(search_id, limit=20) -> list[dict]` — latest cheapest result per trip key, by price; dict keys `origin, destination, depart, ret, nights, price, airline, stops, depart_time, checked_at`
- `history(search_id) -> list[dict]` — per pass `{pass_id, started_at, finished: bool, cheapest}` (only passes with ≥1 price)
- `all_time_low(search_id) -> int | None`
- [ ] Tests: deals use latest observation per trip (a later higher price replaces an earlier lower one), new search hides old deals, `checked_keys` includes empty-result trips, history/all-time-low values.
- [ ] Implement, test, commit.

### Task 4: Search engine
**Files:** Create `japanflights/engine.py`; Test `tests/test_engine.py`
**Interfaces — Consumes:** Tasks 1–3. **Produces:** `class Engine(store, fetch=fetch_offers, sleep=interruptible, notify=lambda title, msg: None, delay=(15, 30), backoff=600)`:
- `start()` (sets state `running=True`, launches daemon thread), `stop()`, `is_running -> bool`, `status() -> dict` `{running, checked, total, message, last_error}`.
- `apply_settings(s) -> list[str]` — validates; if OK, stops, `store.save_settings`, restarts if it was running. Returns problems.
- Loop: resume `open_pass` or start one; skip `checked_keys`; for each trip fetch, record, sleep random delay; on new all-time low or price ≤ `alert_price`, call `notify` once per new low. On `SourceError`: count; at 3 in a row, message `"Google isn't answering right now — trying again at HH:MM."` and sleep `backoff`. Finish pass, start next. Stop interrupts sleeps promptly (use `threading.Event.wait`).
- [ ] Tests with fake fetch and zero delays: completes a pass and starts another; resumes skipping already-checked trips; 3 failures trigger backoff message and thread survives; notify fires on new low only; `apply_settings` with bad input returns problems and doesn't touch store.
- [ ] Implement, test, commit.

### Task 5: Local web server + UI page
**Files:** Create `japanflights/server.py`, `japanflights/web/index.html`, `japanflights/web/app.js`, `japanflights/web/style.css`; Test `tests/test_server.py`
**Interfaces — Produces:** `make_server(engine, store, port) -> ThreadingHTTPServer` (raises `OSError` if port taken); `ping(port) -> bool` (GET `/api/ping` → `{"app": "japanflights"}`).
- Routes: `GET /` + static; `GET /api/state` → `{settings, status, deals (each with url), history, all_time_low, autostart}`; `POST /api/settings` (JSON settings) → `{ok, problems}`; `POST /api/start`, `POST /api/stop`; `POST /api/autostart {enabled}`.
- UI: one page, friendly. Top: big Start/Stop button + status line. Form card (airports as comma-separated text with hint "3-letter airport code, like LAX"; Tokyo/Osaka checkboxes; two date pickers; nights min/max; travellers; currency select; optional alert price) with "Save search" and the count "This will check N flight combinations". Deals table with a **View** button per row opening the URL in a new tab. Price-history chart as hand-drawn inline SVG (no external libraries; works offline). Polls `/api/state` every 5 s.
- [ ] Tests: start server on free port with fake engine/store, hit each route; `ping` true for ours, false for closed port; a second `make_server` on same port raises `OSError`.
- [ ] Implement, test; screenshot the page with Playwright and check it looks right; commit.

### Task 6: App shell — tray, autostart, notifications, entry point
**Files:** Create `japanflights/paths.py` (data dir), `japanflights/autostart.py`, `japanflights/main.py`, `requirements.txt`; Test `tests/test_autostart.py`
**Interfaces — Produces:** `data_dir() -> Path`; `autostart.command() -> list[str]` (`[sys.executable, "--background"]` when frozen); `autostart.macos_plist(cmd) -> bytes`; `enable()/disable()/is_enabled()` — Windows `HKCU\...\CurrentVersion\Run` value `JapanFlightTracker`, macOS `~/Library/LaunchAgents/com.japanflights.tracker.plist`, no-op elsewhere / when not frozen.
- `main()`: if `ping(47321)` → open browser to it (unless `--background`) and exit. Else build Store/Engine/server, run server thread, resume if state `running`, enable autostart on first run, open browser unless `--background`, run tray icon (red-circle-on-white image drawn with Pillow) on main thread; tray Open / Pause-Resume / Quit. `notify`: Windows `icon.notify`, macOS `osascript display notification`. Log to `data_dir()/app.log`.
- [ ] Tests: plist contains `RunAtLoad` and the command; `command()` includes `--background`.
- [ ] Implement; smoke-run `python -m japanflights.main --background --no-tray` headless here and hit `/api/state`; commit.

### Task 7: Packaging + instructions
**Files:** Create `japanflights.spec`, `.github/workflows/build.yml`, rewrite `README.md`
- Spec: one-folder-free onefile build named `JapanFlightTracker` including `japanflights/web`; macOS `BUNDLE` with `LSUIElement=True`.
- Workflow: on push to the branch / tags / manual; matrix windows-latest + macos-latest; run pytest, PyInstaller, upload `JapanFlightTracker-Windows.zip` / `JapanFlightTracker-Mac.zip` as artifacts.
- README: plain-English "How to install" for each OS including the first-open security warning steps, how to use, how to stop.
- [ ] Push; check the workflow run passes; commit fixes as needed.
