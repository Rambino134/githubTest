# Japan Flight Finder

A little app that keeps looking for the cheapest round-trip flights to Japan, all day,
while your computer is on. It shows the best prices it has found, a **View** button to
see each one on Google Flights, and a chart of whether prices are going up or down.

---

## Installing it

1. Download **JapanFlightFinder-Windows.zip** and open it.
2. Drag **Japan Flight Finder.exe** onto your Desktop (or into your Documents folder).
3. Double-click it.
4. Windows may show a blue box saying *"Windows protected your PC"*. That's normal for
   small home-made apps. Click **More info**, then **Run anyway**. You only do this once.

---

## Using it

1. When the app opens, a page appears in your web browser.
2. **Your trip is already filled in**: Chicago (ORD) to Tokyo or Osaka, leaving between
   May 22 and early June 2027, back by June 14, staying 12–16 nights.
   Just press **Start searching**. To change anything, click **Change trip details**:
   - **Flying from**: your airport's 3-letter code (like `LAX`). You can add more than one: `LAX, SFO`.
   - **Flying to**: Tokyo and Osaka are already ticked. Untick any you don't want.
   - **Earliest day to leave** and **latest day to come back**.
   - **Shortest / longest trip**: how many nights you'd like to stay.
   - Optional: **Alert me below** a price, to get a pop-up when it finds something that cheap.
3. After changing details, press **Save trip**.

That's it. It checks one flight combination every 15–30 seconds (slowly on purpose, so
Google doesn't block it) and starts over when it's checked them all.

- **You can close the browser page.** It keeps searching in the background.
- **To see it again:** click the little **red dot icon** near the clock in the bottom-right
  (you may need to click the **^** arrow to see it),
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
  then `python -m japanflights.main`.
  The preset trip is `default_settings()` in `japanflights/config.py`. Tests: `pip install pytest && python -m pytest`.
- GitHub Actions (`.github/workflows/build.yml`) builds the Windows `.exe` on every push; download them from the run's **Artifacts**. Push a tag like `v1.0.0` to also
  publish them as a GitHub Release (easier link to share).
- Data and the log file (`app.log`) live in `%APPDATA%\JapanFlightTracker`.
- Prices are read with the `fast-flights` library. If Google changes its site and searches
  start failing, try upgrading that library first. The price source is isolated in
  `japanflights/source.py` if it ever needs replacing with a paid API.
- Design: `docs/superpowers/specs/`, plan: `docs/superpowers/plans/`.
