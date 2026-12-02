# Japan Flight Finder

A little app that keeps looking for the cheapest round-trip flights to Japan, all day,
while your computer is on. It shows the best prices it has found, a **View** button to
see each one on Google Flights, and a chart of whether prices are going up or down.

---

## Installing it

### On Windows
1. Download **JapanFlightFinder-Windows.zip** and open it.
2. Drag **Japan Flight Finder.exe** onto your Desktop (or into your Documents folder).
3. Double-click it.
4. Windows may show a blue box saying *"Windows protected your PC"*. That's normal for
   small home-made apps. Click **More info**, then **Run anyway**. You only do this once.

### On a Mac
1. Download **JapanFlightFinder-Mac.zip** and double-click it to unzip.
2. Drag **Japan Flight Finder** into your **Applications** folder.
3. Double-click it. The Mac will say it *can't check the app for malicious software* —
   click **Done** (not "Move to Trash").
4. Open **System Settings → Privacy & Security**, scroll down, and click **Open Anyway**
   next to "Japan Flight Finder". Enter your password if asked. You only do this once.

---

## Using it

1. When the app opens, a page appears in your web browser.
2. Fill in **Your trip**:
   - **Flying from**: your airport's 3-letter code (like `LAX`). You can add more than one: `LAX, SFO`.
   - **Flying to**: Tokyo and Osaka are already ticked. Untick any you don't want.
   - **Earliest day to leave** and **latest day to come back**.
   - **Shortest / longest trip**: how many nights you'd like to stay.
   - Optional: **Alert me below** a price, to get a pop-up when it finds something that cheap.
3. Press **Save trip**, then **Start searching**.

That's it. It checks one flight combination every 15–30 seconds (slowly on purpose, so
Google doesn't block it) and starts over when it's checked them all.

- **You can close the browser page.** It keeps searching in the background.
- **To see it again:** click the little **red dot icon** near the clock
  (Windows: bottom-right, you may need to click the **^** arrow; Mac: top-right menu bar),
  then **Open Japan Flight Finder**. Or just open the app again.
- **It starts by itself** when the computer turns on, and picks up where it left off.
  You can turn that off with the checkbox at the bottom of the page.
- **To stop it completely:** red dot icon → **Quit**.

## Good to know
- Prices come from Google Flights. Always double-check the price on the booking page
  before you buy — prices change quickly.
- If the page says *"Google isn't answering right now"*, it'll keep trying by itself.
- Your searches are only stored on this computer.

---

## For the person maintaining this

- Code is in `japanflights/` (Python 3.12). Run from source: `pip install -r requirements.txt`
  then `python -m japanflights.main`. Tests: `pip install pytest && python -m pytest`.
- GitHub Actions (`.github/workflows/build.yml`) builds the Windows `.exe` and Mac `.app` on
  every push; download them from the run's **Artifacts**. Push a tag like `v1.0.0` to also
  publish them as a GitHub Release (easier link to share).
- Data and the log file (`app.log`) live in `%APPDATA%\JapanFlightTracker` (Windows) or
  `~/Library/Application Support/JapanFlightTracker` (Mac).
- Prices are read with the `fast-flights` library. If Google changes its site and searches
  start failing, try upgrading that library first. The price source is isolated in
  `japanflights/source.py` if it ever needs replacing with a paid API.
- Design: `docs/superpowers/specs/`, plan: `docs/superpowers/plans/`.
