#!/usr/bin/env python3
"""
Renders a Kindle-friendly weather dashboard PNG (8-bit grayscale, no alpha).

Data: Open-Meteo (free, no API key).  Needs: pip install pillow

  python render_weather.py                 # uses config.json
  python render_weather.py --demo          # fake data, no internet needed
  python render_weather.py --width 1072 --height 1448 --out weather.png
"""
import argparse
import json
import math
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from PIL import Image, ImageDraw, ImageFont, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))

# ----------------------------------------------------------------- fonts
BOLD_FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
REG_FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def find_font(paths):
    for p in paths:
        if os.path.exists(p):
            return p
    return None


# ------------------------------------------------------- weather codes
# WMO code -> (label, icon)
def describe(code):
    if code == 0:
        return "Clear", "clear"
    if code in (1, 2):
        return "Partly cloudy", "partly"
    if code == 3:
        return "Cloudy", "cloud"
    if code in (45, 48):
        return "Fog", "fog"
    if code in (51, 53, 55, 56, 57):
        return "Drizzle", "rain"
    if code in (61, 63, 65, 66, 67, 80, 81, 82):
        return "Rain", "rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "Snow", "snow"
    if code in (95, 96, 99):
        return "Thunderstorm", "storm"
    return "Cloudy", "cloud"


# ------------------------------------------------------------ data
def fetch(cfg):
    q = {
        "latitude": cfg["lat"],
        "longitude": cfg["lon"],
        "current": "temperature_2m,weather_code,is_day",
        "hourly": "temperature_2m,weather_code,precipitation_probability,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "precipitation_probability_max,sunrise,sunset",
        "temperature_unit": "fahrenheit" if cfg["units"] == "F" else "celsius",
        "timezone": "auto",
        "forecast_days": 4,
    }
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q)
    # Open-Meteo sometimes says "429 too many requests" to GitHub's shared computers,
    # so wait and try again a few times before giving up.
    last = None
    for attempt, wait in enumerate([0, 10, 30, 60, 120]):
        if wait:
            print("weather busy, waiting %d s then trying again (try %d)" % (wait, attempt + 1))
            time.sleep(wait)
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.load(r)
        except Exception as e:
            last = e
            print("weather fetch problem:", type(e).__name__, getattr(e, "code", ""))
    raise last


def demo_data():
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    hours = [now + timedelta(hours=i) for i in range(-now.hour, 96 - now.hour)]
    codes = [3, 3, 61, 61, 2, 0, 71]
    return {
        "current": {"time": now.strftime("%Y-%m-%dT%H:%M"), "temperature_2m": 41.3,
                    "weather_code": 3, "is_day": 1},
        "hourly": {
            "time": [h.strftime("%Y-%m-%dT%H:%M") for h in hours],
            "temperature_2m": [40 + (i % 12) - 3 for i in range(len(hours))],
            "weather_code": [codes[(i // 2) % len(codes)] for i in range(len(hours))],
            "precipitation_probability": [(i * 7) % 90 for i in range(len(hours))],
            "is_day": [1 if 7 <= h.hour < 17 else 0 for h in hours],
        },
        "daily": {
            "time": [(now + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(4)],
            "weather_code": [3, 61, 71, 0],
            "temperature_2m_max": [46, 44, 33, 38],
            "temperature_2m_min": [34, 36, 25, 27],
            "precipitation_probability_max": [20, 80, 60, 5],
            "sunrise": [(now + timedelta(days=i)).strftime("%Y-%m-%dT07:12") for i in range(4)],
            "sunset": [(now + timedelta(days=i)).strftime("%Y-%m-%dT16:48") for i in range(4)],
        },
    }



# ------------------------------------------------------------ traffic
# TomTom Traffic Incidents (free key: developer.tomtom.com). The key is read
# from the TOMTOM_KEY environment variable (a GitHub secret), never from the
# repository, so it stays private.
TRAFFIC_BBOX = [-75.80, 41.30, -75.50, 41.55]      # west, south, east, north (Scranton area)
CATEGORY = {1: "Crash", 2: "Fog", 3: "Hazard", 4: "Heavy rain", 5: "Ice", 6: "Slow traffic",
            7: "Lane closed", 8: "Road closed", 9: "Roadwork", 10: "High wind", 11: "Flooding",
            12: "Detour", 14: "Stalled vehicle"}
# higher = more worth showing on a small panel
CAT_WEIGHT = {8: 9, 1: 8, 7: 6, 6: 6, 14: 5, 5: 5, 11: 5, 3: 4, 12: 3, 9: 2}


def _get_json(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def geocode(addr, key, lat, lon):
    q = urllib.parse.quote(addr)
    url = ("https://api.tomtom.com/search/2/geocode/%s.json?" % q +
           urllib.parse.urlencode({"key": key, "limit": 1, "countrySet": "US",
                                   "lat": lat, "lon": lon, "radius": 40000}))
    res = _get_json(url).get("results") or []
    if not res:
        raise ValueError("address not found: " + addr)
    pos = res[0]["position"]
    print("address found")
    return pos["lat"], pos["lon"]


def fetch_route(tcfg, key, cfg):
    """Drive time now vs. usual between two addresses. Returns a dict (or raises)."""
    a = geocode(tcfg["from"], key, cfg["lat"], cfg["lon"])
    b = geocode(tcfg["to"], key, cfg["lat"], cfg["lon"])
    url = ("https://api.tomtom.com/routing/1/calculateRoute/%f,%f:%f,%f/json?" % (a + b) +
           urllib.parse.urlencode({"key": key, "traffic": "true", "travelMode": "car",
                                   "computeTravelTimeFor": "all"}))
    route = _get_json(url)["routes"][0]
    sm = route["summary"]
    pts = [(pt["latitude"], pt["longitude"]) for leg in route["legs"] for pt in leg["points"]]
    now = sm["travelTimeInSeconds"]
    usual = sm.get("noTrafficTravelTimeInSeconds", now)
    return {"from": tcfg.get("from_label") or tcfg["from"].split(",")[0],
            "to": tcfg.get("to_label") or tcfg["to"].split(",")[0],
            "now_min": max(1, round(now / 60)), "usual_min": max(1, round(usual / 60)),
            "delay_min": round(sm.get("trafficDelayInSeconds", 0) / 60),
            "miles": sm.get("lengthInMeters", 0) / 1609.34, "points": pts}


def _near_route(coords, pts, max_m=200):
    """True if any (lon, lat) in coords is within max_m of the route polyline's points."""
    for lon, lat in coords:
        k = math.cos(math.radians(lat)) * 111320.0
        for plat, plon in pts:
            if abs(plat - lat) * 110540 < max_m and abs(plon - lon) * k < max_m:
                if math.hypot((plat - lat) * 110540, (plon - lon) * k) < max_m:
                    return True
    return False


def fetch_traffic(cfg):
    """Returns (state, incidents, route): state is 'ok', 'nokey', 'error' or 'off'."""
    tcfg = cfg.get("traffic") or {}
    if tcfg.get("enabled", True) is False:
        return "off", [], None
    key = os.environ.get("TOMTOM_KEY") or tcfg.get("key")
    if not key:
        return "nokey", [], None

    route = None
    tcfg = dict(tcfg)
    tcfg["from"] = os.environ.get("TRAFFIC_FROM") or tcfg.get("from")
    tcfg["to"] = os.environ.get("TRAFFIC_TO") or tcfg.get("to")
    if tcfg["from"] and tcfg["to"]:
        try:
            route = fetch_route(tcfg, key, cfg)
        except Exception as e:
            print("route lookup failed:", type(e).__name__)

    if route:
        lats = [p[0] for p in route["points"]]; lons = [p[1] for p in route["points"]]
        pad = 0.01
        bbox = [min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad]
    else:
        bbox = tcfg.get("bbox", TRAFFIC_BBOX)

    fields = ("{incidents{geometry{type,coordinates},properties{iconCategory,magnitudeOfDelay,"
              "events{description,iconCategory},from,to,length,delay,roadNumbers}}}")
    q = {"key": key, "bbox": ",".join("%.5f" % v for v in bbox),
         "fields": fields, "language": "en-US", "timeValidityFilter": "present"}
    url = "https://api.tomtom.com/traffic/services/5/incidentDetails?" + urllib.parse.urlencode(q)
    try:
        raw = _get_json(url)
    except Exception as e:                      # never let traffic break the weather picture
        print("traffic fetch failed:", type(e).__name__)
        return ("ok", [], route) if route else ("error", [], None)
    out = []
    for inc in raw.get("incidents", []):
        pr = inc.get("properties", {})
        if route:                               # only incidents actually on the drive
            g = inc.get("geometry") or {}
            c = g.get("coordinates") or []
            if g.get("type") == "Point":
                c = [c]
            elif c and isinstance(c[0][0], list):
                c = [pt for part in c for pt in part]
            if not _near_route(c, route["points"]):
                continue
        cat = pr.get("iconCategory", 0)
        if cat == 0 and pr.get("events"):
            cat = pr["events"][0].get("iconCategory", 0)
        roads = pr.get("roadNumbers") or []
        road = ", ".join(roads[:2]) if roads else (pr.get("from") or pr.get("to") or "Local road")
        label = CATEGORY.get(cat)
        if not label and pr.get("events"):
            label = pr["events"][0].get("description") or "Incident"
        mag = pr.get("magnitudeOfDelay") or 0
        delay = pr.get("delay") or 0
        out.append({"road": road, "label": label or "Incident", "mag": mag,
                    "delay_min": round(delay / 60) if delay else 0,
                    "score": mag * 10 + CAT_WEIGHT.get(cat, 1)})
    out.sort(key=lambda i: -i["score"])
    if route:
        route.pop("points")
    return "ok", out, route


def demo_traffic():
    return "ok", [
        {"road": "I-81 N", "label": "Crash", "mag": 3, "delay_min": 12, "score": 38},
        {"road": "Main Ave", "label": "Lane closed", "mag": 1, "delay_min": 0, "score": 16},
        {"road": "Boulevard Ave", "label": "Roadwork", "mag": 0, "delay_min": 0, "score": 2},
    ], {"from": "510 Boulevard Ave", "to": "800 N South Rd",
        "now_min": 14, "usual_min": 11, "delay_min": 3, "miles": 6.2}


def fit(p, text, size, bold, max_w):
    """Shortens text with an ellipsis so it fits max_w logical pixels."""
    f = p.font(size, bold)
    if f.getlength(text) / S <= max_w:
        return text
    while len(text) > 1 and f.getlength(text + "\u2026") / S > max_w:
        text = text[:-1]
    return text.rstrip() + "\u2026"


def draw_incident_rows(p, items, x0, x1, y, y1, max_rows, row_h=46):
    w = x1 - x0
    shown = 0
    for it in items:
        if y + row_h > y1 or shown >= max_rows:
            break
        bar = 8 if it["mag"] >= 3 else 4          # heavier marker for bigger delays
        p.d.rectangle([x0 * S, (y + 3) * S, (x0 + bar) * S, (y + 38) * S], fill=0)
        p.text(x0 + bar + 8, y, fit(p, it["road"], 18, True, w - bar - 8), 18, True)
        detail = it["label"] + (" \u00b7 +%d min" % it["delay_min"] if it["delay_min"] else "")
        p.text(x0 + bar + 8, y + 22, fit(p, detail, 15, False, w - bar - 8), 15, False, fill=70)
        y += row_h
        shown += 1
    return y, shown


def draw_traffic(p, traffic, x0, x1, y0, y1):
    """The traffic panel, in the gap between the big date and the mascot."""
    state, items = traffic[0], traffic[1]
    route = traffic[2] if len(traffic) > 2 else None
    w = x1 - x0
    p.text(x0, y0, "TRAFFIC", 16, True)
    p.line(x0, y0 + 24, x1, y0 + 24, 2)
    y = y0 + 34
    if state in ("nokey", "error", "off"):
        msg = {"nokey": ("Add a free TomTom", "key to see traffic"),
               "error": ("Traffic isn't", "available right now"),
               "off": ("Traffic is off", "")}[state]
        p.text(x0, y + 6, msg[0], 18, True, fill=60)
        p.text(x0, y + 30, msg[1], 18, False, fill=90)
        return
    if route:
        p.text(x0, y, fit(p, route["from"], 14, False, w), 14, False, fill=70)
        p.text(x0, y + 17, fit(p, "to " + route["to"], 14, False, w), 14, False, fill=70)
        y += 40
        p.text(x0, y, "%d min" % route["now_min"], 46, True)
        y += 54
        ratio = route["delay_min"] / float(route["usual_min"])
        word = "Clear roads" if ratio < 0.1 else ("Some traffic" if ratio < 0.3 else "Heavy traffic")
        extra = " \u00b7 +%d" % route["delay_min"] if route["delay_min"] > 0 else ""
        p.text(x0, y, fit(p, "%s%s" % (word, extra), 17, True, w), 17, True)
        p.text(x0, y + 21, "Usual: %d min" % route["usual_min"], 15, False, fill=90)
        y += 48
        if not items:
            p.text(x0, y, "No incidents on route", 15, False, fill=90)
            return
        y, shown = draw_incident_rows(p, items, x0, x1, y, y1, 2, 44)
        if len(items) > shown and y + 16 <= y1:
            p.text(x0, y, "+%d more on route" % (len(items) - shown), 14, False, fill=110)
        return
    # no route set up: show incidents for the whole area
    if not items:
        p.text(x0, y + 6, "All clear", 34, True)
        p.text(x0, y + 52, "No incidents reported", 15, False, fill=90)
        p.text(x0, y + 72, "around Scranton", 15, False, fill=90)
        return
    y, shown = draw_incident_rows(p, items, x0, x1, y, y1, 4, 50)
    if len(items) > shown and y + 18 <= y1:
        p.text(x0, y, "+%d more nearby" % (len(items) - shown), 14, False, fill=110)


# ------------------------------------------------------------ drawing
S = 2  # supersampling factor


class Painter:
    def __init__(self, lw, lh):
        self.lw, self.lh = lw, lh
        self.img = Image.new("L", (lw * S, lh * S), 255)
        self.d = ImageDraw.Draw(self.img)
        self._fonts = {}
        self.bold_path = find_font(BOLD_FONTS)
        self.reg_path = find_font(REG_FONTS)

    def font(self, size, bold):
        key = (size, bold)
        if key not in self._fonts:
            path = self.bold_path if bold else self.reg_path
            self._fonts[key] = (ImageFont.truetype(path, int(size * S)) if path
                                else ImageFont.load_default())
        return self._fonts[key]

    def text(self, x, y, s, size, bold=False, anchor="la", fill=0):
        self.d.text((x * S, y * S), s, font=self.font(size, bold), fill=fill, anchor=anchor)

    def line(self, x0, y0, x1, y1, w=2, fill=0):
        self.d.line([x0 * S, y0 * S, x1 * S, y1 * S], fill=fill, width=max(1, int(w * S)))

    def rrect(self, x0, y0, x1, y1, r=12, fill=255, outline=0, width=3):
        self.d.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], radius=r * S, fill=fill,
                                 outline=outline, width=int(width * S))

    # ---- icons (drawn in a 100-unit box centred on cx, cy) ----
    def _cloud(self, cx, cy, u, stroke):
        circles = [(-24, 6, 20), (-2, -8, 28), (24, 4, 22)]
        rect = (-24, 6, 24, 26)
        t = stroke
        for x, y, r in circles:
            self.d.ellipse([cx + (x - r - t) * u, cy + (y - r - t) * u,
                            cx + (x + r + t) * u, cy + (y + r + t) * u], fill=0)
        self.d.rectangle([cx + (rect[0] - t) * u, cy + (rect[1] - t) * u,
                          cx + (rect[2] + t) * u, cy + (rect[3] + t) * u], fill=0)
        for x, y, r in circles:
            self.d.ellipse([cx + (x - r) * u, cy + (y - r) * u,
                            cx + (x + r) * u, cy + (y + r) * u], fill=255)
        self.d.rectangle([cx + rect[0] * u, cy + rect[1] * u,
                          cx + rect[2] * u, cy + rect[3] * u], fill=255)

    def _sun(self, cx, cy, u):
        import math
        r = 19
        self.d.ellipse([cx - r * u, cy - r * u, cx + r * u, cy + r * u], fill=255, outline=0,
                       width=max(1, int(4.5 * u)))
        for i in range(8):
            a = math.pi / 4 * i
            x0, y0 = cx + math.cos(a) * 29 * u, cy + math.sin(a) * 29 * u
            x1, y1 = cx + math.cos(a) * 42 * u, cy + math.sin(a) * 42 * u
            self.d.line([x0, y0, x1, y1], fill=0, width=max(1, int(4.5 * u)))

    def _moon(self, cx, cy, u):
        r = 24
        self.d.ellipse([cx - r * u, cy - r * u, cx + r * u, cy + r * u], fill=0)
        self.d.ellipse([cx + (8 - 21) * u, cy + (-8 - 21) * u,
                        cx + (8 + 21) * u, cy + (-8 + 21) * u], fill=255)

    def icon(self, kind, x, y, size, night=False):
        cx, cy = x * S, y * S
        u = size / 100.0 * S
        stroke = 4.2
        body = self._moon if night else self._sun
        if kind == "clear":
            body(cx, cy, u * 1.1)
        elif kind == "partly":
            body(cx - 14 * u, cy - 14 * u, u * 0.7)
            self._cloud(cx + 8 * u, cy + 10 * u, u * 0.78, stroke)
        elif kind == "cloud":
            self._cloud(cx, cy, u * 0.95, stroke)
        elif kind == "fog":
            for i, (w, dy) in enumerate([(44, -26), (36, -9), (44, 8), (30, 25)]):
                off = 6 if i % 2 else -6
                self.d.line([cx + (off - w) * u, cy + dy * u, cx + (off + w) * u, cy + dy * u],
                            fill=0, width=int(5 * u))
        elif kind in ("rain", "snow", "storm"):
            self._cloud(cx, cy - 14 * u, u * 0.85, stroke)
            if kind == "rain":
                for dx in (-22, 0, 22):
                    self.d.line([cx + (dx + 6) * u, cy + 24 * u, cx + (dx - 4) * u, cy + 44 * u],
                                fill=0, width=int(4.5 * u))
            elif kind == "snow":
                for dx, dy in ((-22, 30), (0, 40), (22, 30)):
                    r = 4.5
                    self.d.ellipse([cx + (dx - r) * u, cy + (dy - r) * u,
                                    cx + (dx + r) * u, cy + (dy + r) * u], fill=0)
            else:
                pts = [(6, 18), (-10, 38), (2, 38), (-6, 54), (16, 32), (4, 32), (12, 18)]
                self.d.polygon([(cx + px * u, cy + py * u) for px, py in pts], fill=0)


def fmt_hour(dt, clock24):
    if clock24:
        return dt.strftime("%H:00")
    return "%d %s" % (dt.hour % 12 or 12, "AM" if dt.hour < 12 else "PM")


def fmt_time(dt, clock24):
    if clock24:
        return dt.strftime("%H:%M")
    return "%d:%02d %s" % (dt.hour % 12 or 12, dt.minute, "AM" if dt.hour < 12 else "PM")


TOOLBAR_H = 96   # logical pixels reserved at the bottom (of a 1024-high layout)
TOOLBAR_LABELS = ["REFRESH", "STATUS", "LIGHT -", "LIGHT +", "CLOSE"]


def render(data, cfg, traffic=None):
    W, H = cfg["width"], cfg["height"]
    LW = 758
    LH = round(LW * H / W)
    TB = TOOLBAR_H if cfg.get("toolbar", True) else 0
    CH = LH - TB                      # height of the dashboard area above the toolbar
    p = Painter(LW, LH)
    unit = "\u00b0"
    clock24 = cfg["clock"] == 24

    cur = data["current"]
    now = datetime.fromisoformat(cur["time"])
    hourly, daily = data["hourly"], data["daily"]

    # ---- header
    p.text(40, 14, cfg["name"].upper(), 16, True)
    p.text(LW - 40, 14, "Updated " + fmt_time(now, clock24), 16, False, "ra", fill=90)
    p.line(40, 42, LW - 40, 42, 2)

    # ---- current conditions
    label, icon = describe(cur["weather_code"])
    night = not cur.get("is_day", 1)
    p.icon(icon, 122, 152, 165, night)
    t = round(cur["temperature_2m"])
    p.text(236, 52, "%d%s" % (t, unit), 124, True)
    p.text(244, 208, label, 36)

    hi, lo = round(daily["temperature_2m_max"][0]), round(daily["temperature_2m_min"][0])
    rain = daily["precipitation_probability_max"][0]
    sr = datetime.fromisoformat(daily["sunrise"][0])
    ss = datetime.fromisoformat(daily["sunset"][0])
    rx = LW - 40
    p.text(rx, 60, "%d%s / %d%s" % (hi, unit, lo, unit), 40, True, "ra")
    p.text(rx, 112, "High / Low", 18, False, "ra", fill=110)
    p.text(rx, 142, "Rain %s%%" % rain, 28, False, "ra")
    p.text(rx, 184, "Sunrise " + fmt_time(sr, clock24), 22, False, "ra", fill=60)
    p.text(rx, 214, "Sunset " + fmt_time(ss, clock24), 22, False, "ra", fill=60)
    p.line(40, 262, LW - 40, 262, 2)

    # ---- hourly strip (every 2 hours, 7 columns)
    key = cur["time"][:13] + ":00"
    start = hourly["time"].index(key) if key in hourly["time"] else 0
    cols = 7
    colw = (LW - 80) / cols
    for i in range(cols):
        idx = start + i * 2
        if idx >= len(hourly["time"]):
            break
        cx = 40 + colw * (i + 0.5)
        dt = datetime.fromisoformat(hourly["time"][idx])
        _, ic = describe(hourly["weather_code"][idx])
        p.text(cx, 276, "Now" if i == 0 else fmt_hour(dt, clock24), 18, i == 0, "ma")
        p.icon(ic, cx, 340, 58, not hourly["is_day"][idx])
        p.text(cx, 380, "%d%s" % (round(hourly["temperature_2m"][idx]), unit), 27, True, "ma")
        p.text(cx, 418, "%d%%" % (hourly["precipitation_probability"][idx] or 0), 17, False,
               "ma", fill=100)
    p.line(40, 454, LW - 40, 454, 2)

    # ---- next three days
    row_h = 58
    for i in range(1, 4):
        y = 466 + (i - 1) * row_h
        dt = datetime.fromisoformat(daily["time"][i])
        name = "Tomorrow" if i == 1 else dt.strftime("%A")
        _, ic = describe(daily["weather_code"][i])
        p.text(40, y + 12, name, 28)
        p.icon(ic, 330, y + 27, 50)
        p.text(430, y + 17, "%s%%" % daily["precipitation_probability_max"][i], 22, False,
               fill=100)
        p.text(LW - 150, y + 10, "%d%s" % (round(daily["temperature_2m_max"][i]), unit), 32,
               True, "ra")
        p.text(LW - 40, y + 10, "%d%s" % (round(daily["temperature_2m_min"][i]), unit), 32,
               False, "ra", fill=90)
    p.line(40, 466 + 3 * row_h + 4, LW - 40, 466 + 3 * row_h + 4, 2)

    # ---- big date (bottom-left); mascot goes bottom-right (pasted after downscale)
    p.text(36, CH - 90, str(now.day), 150, True, "ls")
    p.text(44, CH - 80, now.strftime("%A"), 28, False, "la", fill=60)
    p.text(44, CH - 48, "%s %d" % (now.strftime("%B"), now.year), 28, True, "la")

    # ---- traffic: between the big date and the mascot
    if traffic is not None:
        draw_traffic(p, traffic, 302, 508, CH - 262, CH - 8)

    # ---- toolbar (touch buttons, handled by the Kindle script)
    if TB:
        y0 = CH
        p.line(0, y0, LW, y0, 3)
        n = len(TOOLBAR_LABELS)
        cw = LW / n
        for i, lab in enumerate(TOOLBAR_LABELS):
            x0, x1 = i * cw + 8, (i + 1) * cw - 8
            close = (i == n - 1)
            p.rrect(x0, y0 + 14, x1, LH - 14, 14, fill=0 if close else 255, outline=0, width=3)
            p.text((x0 + x1) / 2, (y0 + 14 + LH - 14) / 2, lab, 20, True, "mm",
                   fill=255 if close else 0)

    img = p.img.resize((W, H), Image.LANCZOS).convert("L")
    add_mascot(img, cfg, LW, LH, TB)
    if cfg.get("rotate"):
        img = img.rotate(cfg["rotate"], expand=True)
    return img



def render_confirm(cfg):
    """The 'Exit?' prompt shown when CLOSE is tapped. The Kindle script treats
    the left half (y 620-1000 of 1448) as YES and the right half as NO."""
    W, H = cfg["width"], cfg["height"]
    LW = 758
    LH = round(LW * H / W)
    k = LW / W                                   # physical -> logical
    p = Painter(LW, LH)
    p.rrect(40, 250, LW - 40, 760, 26, fill=255, outline=0, width=5)
    p.text(LW / 2, 330, "Exit the", 44, True, "mm")
    p.text(LW / 2, 385, "weather dashboard?", 44, True, "mm")
    p.text(LW / 2, 450, "The Kindle will go back to its normal screen.", 19, False, "mm", fill=70)
    yt, yb = 620 * k, 1000 * k
    p.rrect(70 * k, yt + 40 * k, 500 * k, yb - 40 * k, 22, fill=255, outline=0, width=5)
    p.text(285 * k, (yt + yb) / 2, "YES, EXIT", 30, True, "mm")
    p.rrect(572 * k, yt + 40 * k, 1002 * k, yb - 40 * k, 22, fill=0, outline=0, width=5)
    p.text(787 * k, (yt + yb) / 2, "NO, STAY", 30, True, "mm", fill=255)
    p.text(LW / 2, 720, "(it goes back on its own after 15 seconds)", 16, False, "mm", fill=110)
    img = p.img.resize((W, H), Image.LANCZOS).convert("L")
    if cfg.get("rotate"):
        img = img.rotate(cfg["rotate"], expand=True)
    return img


def add_mascot(img, cfg, LW, LH, TB=0):
    """Paste the mascot picture (bottom-right) at final resolution so lines stay crisp."""
    path = cfg.get("mascot")
    if not path:
        return
    if not os.path.isabs(path):
        path = os.path.join(HERE, path)
    if not os.path.exists(path):
        return
    k = img.width / LW
    box_w, box_h = 240 * k, 226 * k          # logical box, bottom-right above the toolbar
    x1, y1 = (LW - 40) * k, (LH - TB - 10) * k
    m = Image.open(path).convert("RGBA")
    bg = Image.new("RGBA", m.size, (255, 255, 255, 255))
    m = Image.alpha_composite(bg, m).convert("L")
    m = ImageOps.autocontrast(m, cutoff=1)
    m = m.point(lambda v: int(255 * (v / 255.0) ** 1.6))   # darken thin pencil lines for e-ink
    scale = min(box_w / m.width, box_h / m.height)
    m = m.resize((round(m.width * scale), round(m.height * scale)), Image.LANCZOS)
    img.paste(m, (round(x1 - m.width), round(y1 - m.height)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--out", default="weather.png")
    ap.add_argument("--demo", action="store_true", help="use fake data (no internet)")
    ap.add_argument("--width", type=int)
    ap.add_argument("--height", type=int)
    ap.add_argument("--units", choices=["F", "C"])
    args = ap.parse_args()

    cfg = {"lat": 41.409, "lon": -75.662, "name": "Scranton", "units": "F", "clock": 12,
           "width": 758, "height": 1024, "rotate": 0,
           "mascot": "assets/mascot.png", "toolbar": True,
           "traffic": {}}
    if os.path.exists(args.config):
        with open(args.config) as f:
            cfg.update(json.load(f))
    for k in ("width", "height", "units"):
        if getattr(args, k):
            cfg[k] = getattr(args, k)

    data = demo_data() if args.demo else fetch(cfg)
    traffic = demo_traffic() if args.demo else fetch_traffic(cfg)
    if traffic[0] == "off":
        traffic = None
    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    render(data, cfg, traffic).save(args.out, optimize=True)
    print("wrote", args.out)
    cpath = os.path.join(out_dir, "confirm.png")
    render_confirm(cfg).save(cpath, optimize=True)
    print("wrote", cpath)


if __name__ == "__main__":
    main()
