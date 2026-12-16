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


def render(data, cfg):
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
           "mascot": "assets/mascot.png", "toolbar": True}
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
