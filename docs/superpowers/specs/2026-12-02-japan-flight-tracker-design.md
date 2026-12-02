# Japan Flight Price Tracker — Design

## Why
The user's girlfriend is planning a trip to Japan and wants cheap tickets. She is not
tech-savvy. The app should do the tedious work: keep checking lots of flight
combinations in the background and show her the cheapest ones, how prices are
moving, and a link to book.

## Goals
- One-click experience: install, open, enter trip details, press **Start**.
- Keeps searching in the background while the computer is on; closing the window
  hides it to the system tray / menu bar instead of quitting.
- "Deep search": she enters a travel range and the app checks every
  departure/return date combination in it, across all the airports she chose.
- Shows the cheapest current options, each with a **Book / View** link.
- Keeps price history and shows it as a simple chart (is it going up or down?).

## Non-goals
- Booking inside the app, accounts, logins, payments.
- Hotels, trains, multi-city itineraries.
- A server / cloud component.

## Anti-goals (failure even if it "works")
- Anything she has to configure in a terminal, settings file, or with API keys.
- Hammering Google so hard the app gets blocked — slow and steady beats fast.
- Crashing silently: if searching stops working, the window must say so plainly.

## Approaches considered
1. **Python desktop app + tray icon (chosen).** Free price source via the
   `fast-flights` library (reads Google Flights). Packaged into an installer by
   GitHub Actions.
2. Electron app — most polished, but ~150 MB and no good free price source, so a
   paid API from day one.
3. Hosted web page — nothing to install, but needs hosting and doesn't "run on
   her computer".

## Inputs she enters (one simple form)
- From airport(s) — e.g. `LAX` (can add more than one)
- To airport(s) — pre-filled with Tokyo (HND, NRT) and Osaka (KIX); she can untick
- Earliest departure date / latest return date (the travel range)
- Trip length: min and max nights (e.g. 7–14)
- Number of travellers (default 1), cabin (default Economy)
- Optional: "Alert me below $___"

## How it behaves
- **Start / Stop** button. Status line: "Searching… 132 of 480 checked · next full
  pass in ~3h" or a plain-language error.
- Search loop builds every (origin, destination, depart date, return date) round
  trip inside the range and trip-length bounds, then works through them with a
  polite delay (~15–30 s random) between queries. When a full pass finishes it
  starts another. Results are saved after every query, so closing/restarting loses
  nothing.
- Close window → app keeps running in tray. Tray menu: Open, Pause/Resume, Quit.
- Option (checkbox, on by default): start automatically when the computer starts,
  and resume searching if it was running before.
- Desktop notification when a new all-time-low price is found (or below her alert
  price).

## What she sees
- **Best deals**: top ~20 cheapest found in the latest pass — dates, route, airline,
  stops, duration, price, when last checked, **View** button that opens Google
  Flights for that exact search in her browser.
- **Price history chart**: cheapest price found per pass over time (one line),
  plus the all-time low.

## Technical shape
- Python 3.12. UI: `pywebview` window showing a small local HTML page (easy to make
  friendly-looking, chart via a bundled chart library). Tray: `pystray`.
- Data: SQLite file in the user's app-data folder (searches, results, passes).
- Price source behind one small interface (`fetch_prices(route, dates, pax)`), so
  `fast-flights` can be swapped for a paid API (e.g. SerpApi) later without
  touching the rest.
- Packaging: PyInstaller, built by GitHub Actions for **both Windows (.exe) and
  Mac (.app)** since we don't yet know which she has. Downloaded from the GitHub
  Actions/Releases page.

## Known risks
- `fast-flights` scrapes Google Flights; Google may block or change it. Mitigation:
  slow pacing, clear error in the UI, swappable source.
- Big ranges = many searches (e.g. 30-day window × 8 trip lengths × 2 origins × 3
  destinations ≈ 1,400 checks ≈ several hours per pass). Acceptable — it runs all
  day — but the UI shows the count up front so it's not mysterious.
- Unsigned apps: Windows SmartScreen / macOS Gatekeeper will warn on first open.
  The README will include short "how to open it the first time" steps.

## Calls made by the builder (not discussed with the user)
- Round trip only; default destinations HND/NRT/KIX.
- Build for both Windows and Mac.
- Pacing, top-20 list, notification behaviour, auto-start default on.

## Update (user request, 2026-12-02)
- Windows only (no Mac build).
- Preset trip saved on first launch so she only presses Start: from Chicago O'Hare (ORD;
  Midway has no Japan flights), leave May 22 – early June 2027, back by June 14, 12–16 nights
  → 150 combinations, about an hour per round.
- UI is a local page in her browser (not a pywebview window); see plan.
