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
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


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

    def toolbar(self):
        # Top bar divided into 4 equal tap zones across LW (758):
        # [0..189]: Close | [189..379]: Refresh | [379..568]: Light | [568..758]: Battery
        bar_h = 48
        self.line(0, bar_h, self.lw, bar_h, 2)
        col = self.lw / 4.0
        for i in range(1, 4):
            self.line(col * i, 8, col * i, bar_h - 8, 1, fill=160)

        # 1. Close icon (X) + label
        cx1 = col * 0.5 - 32
        self.line(cx1 - 7, 17, cx1 + 7, 31, 2.5)
        self.line(cx1 - 7, 31, cx1 + 7, 17, 2.5)
        self.text(cx1 + 14, 24, "Close", 16, True, "lm")

        # 2. Refresh icon (circular arrow) + label
        cx2 = col * 1.5 - 40
        r = 8
        self.d.arc([(cx2 - r) * S, (24 - r) * S, (cx2 + r) * S, (24 + r) * S],
                   start=35, end=315, fill=0, width=max(1, int(2.5 * S)))
        self.d.polygon([((cx2 + r + 3) * S, 20 * S),
                        ((cx2 + r - 4) * S, 20 * S),
                        ((cx2 + r) * S, 13 * S)], fill=0)
        self.text(cx2 + 14, 24, "Refresh", 16, True, "lm")

        # 3. Brightness icon (sun) + label
        cx3 = col * 2.5 - 48
        self._sun(cx3 * S, 24 * S, 0.24 * S)
        self.text(cx3 + 14, 24, "Light", 16, True, "lm")

        # 4. Battery icon + label
        cx4 = col * 3.5 - 44
        self.d.rectangle([(cx4 - 11) * S, 17 * S, (cx4 + 9) * S, 31 * S],
                         outline=0, width=max(1, int(2 * S)))
        self.d.rectangle([(cx4 + 9) * S, 21 * S, (cx4 + 12) * S, 27 * S], fill=0)
        self.d.rectangle([(cx4 - 8) * S, 20 * S, (cx4 + 2) * S, 28 * S], fill=0)
        self.text(cx4 + 18, 24, "Battery", 16, True, "lm")


def fmt_hour(dt, clock24):
    if clock24:
        return dt.strftime("%H:00")
    return "%d %s" % (dt.hour % 12 or 12, "AM" if dt.hour < 12 else "PM")


def fmt_time(dt, clock24):
    if clock24:
        return dt.strftime("%H:%M")
    return "%d:%02d %s" % (dt.hour % 12 or 12, dt.minute, "AM" if dt.hour < 12 else "PM")


def render(data, cfg):
    W, H = cfg["width"], cfg["height"]
    LW = 758
    LH = round(LW * H / W)
    p = Painter(LW, LH)
    unit = "°"
    clock24 = cfg["clock"] == 24

    cur = data["current"]
    now = datetime.fromisoformat(cur["time"])
    hourly, daily = data["hourly"], data["daily"]

    # ---- top toolbar (0..48)
    p.toolbar()

    # ---- header
    p.text(40, 58, cfg["name"].upper(), 16, True)
    p.text(LW - 40, 58, "Updated " + fmt_time(now, clock24), 16, False, "ra", fill=90)
    p.line(40, 84, LW - 40, 84, 2)

    # ---- current conditions
    label, icon = describe(cur["weather_code"])
    night = not cur.get("is_day", 1)
    p.icon(icon, 122, 202, 165, night)
    t = round(cur["temperature_2m"])
    p.text(236, 102, "%d%s" % (t, unit), 120, True)
    p.text(244, 256, label, 35)

    hi, lo = round(daily["temperature_2m_max"][0]), round(daily["temperature_2m_min"][0])
    rain = daily["precipitation_probability_max"][0]
    sr = datetime.fromisoformat(daily["sunrise"][0])
    ss = datetime.fromisoformat(daily["sunset"][0])
    rx = LW - 40
    p.text(rx, 108, "%d%s / %d%s" % (hi, unit, lo, unit), 38, True, "ra")
    p.text(rx, 160, "High / Low", 18, False, "ra", fill=110)
    p.text(rx, 192, "Rain %s%%" % rain, 27, False, "ra")
    p.text(rx, 234, "Sunrise " + fmt_time(sr, clock24), 21, False, "ra", fill=60)
    p.text(rx, 264, "Sunset " + fmt_time(ss, clock24), 21, False, "ra", fill=60)
    p.line(40, 314, LW - 40, 314, 2)

    # ---- hourly strip (every 2 hours, 7 columns)
    start = max(0, hourly["time"].index(cur["time"][:13] + ":00")
                if (cur["time"][:13] + ":00") in hourly["time"] else 0)
    cols = 7
    colw = (LW - 80) / cols
    for i in range(cols):
        idx = start + i * 2
        if idx >= len(hourly["time"]):
            break
        cx = 40 + colw * (i + 0.5)
        dt = datetime.fromisoformat(hourly["time"][idx])
        _, ic = describe(hourly["weather_code"][idx])
        p.text(cx, 332, "Now" if i == 0 else fmt_hour(dt, clock24), 18, i == 0, "ma")
        p.icon(ic, cx, 404, 60, not hourly["is_day"][idx])
        p.text(cx, 446, "%d%s" % (round(hourly["temperature_2m"][idx]), unit), 26, True, "ma")
        p.text(cx, 486, "%d%%" % (hourly["precipitation_probability"][idx] or 0), 17, False,
               "ma", fill=100)
    p.line(40, 524, LW - 40, 524, 2)

    # ---- next three days (divider sits cleanly at y=724, above date & portrait)
    row_h = 60
    for i in range(1, 4):
        y = 538 + (i - 1) * row_h
        dt = datetime.fromisoformat(daily["time"][i])
        name = "Tomorrow" if i == 1 else dt.strftime("%A")
        _, ic = describe(daily["weather_code"][i])
        p.text(40, y + 12, name, 27)
        p.icon(ic, 330, y + 28, 52)
        p.text(430, y + 18, "%s%%" % daily["precipitation_probability_max"][i], 21, False,
               fill=100)
        p.text(LW - 150, y + 10, "%d%s" % (round(daily["temperature_2m_max"][i]), unit), 31,
               True, "ra")
        p.text(LW - 40, y + 10, "%d%s" % (round(daily["temperature_2m_min"][i]), unit), 31,
               False, "ra", fill=90)
    p.line(40, 538 + 3 * row_h + 6, LW - 40, 538 + 3 * row_h + 6, 2)

    # ---- big date (bottom-left); mascot goes bottom-right (pasted after downscale)
    p.text(36, LH - 102, str(now.day), 182, True, "ls")
    p.text(44, LH - 66, now.strftime("%A"), 30, False, "la", fill=60)
    p.text(44, LH - 30, "%s %d" % (now.strftime("%B"), now.year), 28, True, "la")

    img = p.img.resize((W, H), Image.LANCZOS).convert("L")
    add_mascot(img, cfg, LW, LH)
    if cfg.get("rotate"):
        img = img.rotate(cfg["rotate"], expand=True)
    return img


def add_mascot(img, cfg, LW, LH):
    """Paste the mascot picture (bottom-right) below the divider line."""
    path = cfg.get("mascot")
    if not path:
        return
    if not os.path.isabs(path):
        path = os.path.join(HERE, path)
    if not os.path.exists(path):
        return
    k = img.width / LW
    box_w, box_h = 235 * k, 245 * k          # fits cleanly below y=724 without touching Saturday
    x1, y1 = (LW - 40) * k, (LH - 16) * k     # bottom-right corner of the box
    m = Image.open(path).convert("RGBA")
    bg = Image.new("RGBA", m.size, (255, 255, 255, 255))
    m = Image.alpha_composite(bg, m).convert("L")
    m = ImageOps.autocontrast(m, cutoff=1)
    m = m.point(lambda v: int(255 * (v / 255.0) ** 1.6))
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
           "width": 1072, "height": 1448, "rotate": 0,
           "mascot": "assets/mascot.png"}
    if os.path.exists(args.config):
        with open(args.config) as f:
            cfg.update(json.load(f))
    for k in ("width", "height", "units"):
        if getattr(args, k):
            cfg[k] = getattr(args, k)

    data = demo_data() if args.demo else fetch(cfg)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    render(data, cfg).save(args.out, optimize=True)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
