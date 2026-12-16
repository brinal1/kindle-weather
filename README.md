# Kindle Weather Dashboard

A wall-mounted Kindle that shows current weather, the next 12 hours, a 3-day outlook and a big date,
refreshing once an hour.

**How it works (and why it's easy on the battery)**
1. A free GitHub job draws the dashboard as a PNG every hour (data from Open-Meteo, no API key).
2. Your Kindle wakes once an hour, turns Wi-Fi on for a few seconds, downloads the PNG, draws it,
   turns Wi-Fi off, sets an alarm and goes back into deep sleep. E-ink uses no power to hold the picture.

The Kindle does no drawing or weather work itself, so the script is tiny and reliable.

## What you need
- A **jailbroken Kindle with KUAL** installed. The 2022 Kindle Basic has been jailbroken with WinterBreak by other
  owners on firmware 5.17.x, but WinterBreak only works on firmware below 5.18.1 (AdBreak covers 5.18.1 to 5.18.5.0.1),
  so check your firmware version in Settings > Device Info *before* connecting it to Wi-Fi to avoid an auto-update. (Search MobileRead "Kindle jailbreak" for your model and firmware.
  This is required: the stock Kindle can't run custom code.)
- A free GitHub account.

## Setup

### 1. Customize
Edit `config.json`: `name`, `lat`, `lon`, `units` ("F" or "C"), `clock` (12 or 24), and `width`/`height`
for your Kindle's screen:

| Kindle | width x height |
|---|---|
| Basic 2022 (11th gen) | 1072 x 1448 |
| Older Basic / Touch (4th-8th gen) | 600 x 800 |
| Paperwhite 1 & 2 | 758 x 1024 |
| Paperwhite 3, 4, Oasis | 1072 x 1448 |

> Free GitHub Pages needs a **public** repo, so anyone could see your `lat`/`lon`.
> Use a nearby town's coordinates rather than your exact address.

### 2. Publish the image
1. Create a new public GitHub repo (e.g. `kindle-weather`) and upload everything in this folder
   (except `kindle/` if you like).
2. Repo **Settings > Pages**: set the source to the `gh-pages` branch (it appears after the first run).
3. **Actions** tab > "Render Kindle weather image" > **Run workflow**.
4. Your image will be at `https://YOUR-USERNAME.github.io/kindle-weather/weather.png`. Open it to check.

GitHub's hourly schedule can run a few minutes late, and GitHub pauses scheduled jobs on repos with no
activity for 60 days. If the picture stops updating, press "Run workflow" once.

Prefer no GitHub? Run `python render_weather.py --out weather.png` from cron on any always-on computer
and host the file anywhere your Kindle can reach.

### 3. Install on the Kindle
1. Edit `kindle/extensions/weather-dash/settings.conf` and set `IMAGE_URL`.
2. Connect the Kindle by USB and copy the `weather-dash` folder into its `extensions` folder.
3. Open **KUAL > Weather Dashboard > Test: fetch and show once**. You should see the dashboard.
   If it fails, open `/tmp/weather-dash.log` or try `CURL_OPTS="-k"` in `settings.conf`.
4. Plug the Kindle into power for the first run, then choose **Start dashboard (hourly)**.

### Getting your Kindle back
Press the power button. The dashboard hands the screen back to the normal Kindle UI.
It also does this on its own when the battery drops to `LOW_BATT`.

## The mascot picture
The family sketch in the bottom-right is `assets/mascot.png`. Swap in any PNG with that name (transparent or white
background, line art works best on e-ink), or remove the `"mascot"` line from `config.json` to hide it.

## Preview without a Kindle
`python render_weather.py --demo --out preview.png`

## Honest caveats
- I could test the image renderer here, but **not the Kindle scripts on real hardware**.
  Kindle models differ (RTC device, how the UI is stopped, `fbink` vs `eips`), so expect to tweak
  `bin/dash.sh` for your model. The log file helps.
- Battery life depends on model and Wi-Fi strength; with one ~15-second connection per hour it should
  last weeks, but I can't promise a number.
