#!/usr/bin/env python3
"""
Tablica przystankowa ZTP Kraków – odjazdy na żywo (tramwaje i autobusy).
Autor: Xyro

Dane: oficjalne otwarte dane ZTP Kraków (gtfs.ztp.krakow.pl)
      • rozkład jazdy – GTFS (pobierany raz na dobę)
      • czasy na żywo, utrudnienia – GTFS-Realtime (TripUpdates, ServiceAlerts)
      • powietrze i pogoda – Open-Meteo

Uruchomienie
  python tablica_przystankowa.py                      okno z tablicą
  python tablica_przystankowa.py Rondo Mogilskie      inny przystanek (na tę sesję)
  python tablica_przystankowa.py --stop "Teatr Bagatela" --stop "Rondo Mogilskie"
  python tablica_przystankowa.py --kiosk              pełny ekran, bez menu i kursora
  python tablica_przystankowa.py --web 8765 --lan     dodatkowo strona w przeglądarce
  python tablica_przystankowa.py --headless --lan     bez okna: tylko strona w przeglądarce
                                                      (np. na Raspberry Pi → telewizor)

Klawisze: F1 – pierwsze kroki, F2 / PPM – ustawienia, F11 – pełny ekran, ←/→ – zmiana przystanku,
          Spacja – wstrzymaj/wznów rotację, R – odśwież, 1–9 – przystanek nr…, Ctrl+Q – wyjście.

Raspberry Pi / kiosk (przykład autostartu – systemd, plik ~/.config/systemd/user/tablica.service):
    [Unit]
    Description=Tablica przystankowa
    After=graphical-session.target network-online.target
    [Service]
    ExecStart=/usr/bin/python3 /home/pi/tablica_przystankowa.py --kiosk
    Restart=always
    Environment=DISPLAY=:0
    [Install]
    WantedBy=default.target
  potem: systemctl --user enable --now tablica.service
  Wersja bez okna (--headless) nie wymaga tkintera ani środowiska graficznego.

Wymagania: Python 3.8+. tkinter – tylko dla okna. Opcjonalnie: pip install pillow
           (czcionki systemowe jako czcionka LED).
Dane, ustawienia i log: folder ~/.tablica_przystankowa/
"""

import argparse
import csv
import io
import json
import math
import re
import ssl
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import tkinter as tk
    import tkinter.font as tkfont
    from tkinter import filedialog, messagebox, ttk
    HAVE_TK = True
except Exception:              # tryb --headless działa bez tkintera
    tk = None
    HAVE_TK = False

try:
    from PIL import Image, ImageDraw, ImageFont
    HAVE_PIL = True
except Exception:              # Pillow jest opcjonalny
    HAVE_PIL = False

# ───────────────────────── STAŁE ─────────────────────────
APP_NAME = "Tablica przystankowa"
APP_VERSION = "1.0.0"
APP_AUTHOR = "Xyro"
ICON_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAGAAAABgCAMAAADVRocKAAAAwFBMVEULCwsAAAD+pBoZGBcmJiYlJSUnGAZ0RwmNVwuoaQ45IgY8PDxGKgZWNAbvmhcsLCy4cxAiIiJVVVXShRNjPAfEexGcYg01NTUtLS0xMTFISEgwMDAvLy9/f3+ATwr///8vLy+qqqoAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA0v0MFAAAAQHRSTlP+AP/+vNH//////wj///+O//ED/////y1wSAxsUwP/ARADAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAEa+8RAAAAypJREFUeNrtmoluozAQhk2G+OAIRwzk6Lbd93/JBYM5wpCS4GmVakeK9EsB/z4/wGPm3UQYehtifjeb/u85iHDRIK9/1TXxN0Ryqv62BaEtCK97qIM9Hc3d+6QaW7Ch+p9JtqHskUuWhIPD0ILz3knxrcX5tgWhd8qYw8iSqUHoJcCcBiRdL7Gu/o7LNw6hNci987x/gHNEMs4BkcDnFczeTBvaFszKh0gqJYJeysiUEIgv5MTBtgAZANDHXR1FXMvYyGMtWVy0sr48aqVuZGqkAHQYGNqAyBS626UBC4pWFoM8Royng1S9vG1CZVqAjfD7rgvNhJViLPWhkxLiQWLjXLfgz342AsoWJXk5SGllOUjFe9uUz5pwMV1UwR0DkKgUiIGaGUDl5QxdA/amQ8y0lZr1nSHGMhrkzODkhQxdxEFq+6IfQzWVsp8FVhbB3MA3Bj6yiiNV1+sgg16qRgalkc10CWQvuZFphCznvRkDH1vpPBYi5itl1Mv1BkvB+SNXP2wQiLIGCJAZtFBoAEJjYOcWMl+eMBg9/a0coQK/YKvBwAcgNiiJDPRhoYvYMwbYGlA9H6imqer5QLTQeCyl5oQr+RtQIaUIGDEqUjJUcGpU6G9DRfnrUAEvhApTPiUqNO1Co0dF0wJNiYoG14Rj4HYWkT8yfycqdtSocPo8+ImXX/P6Xr44KmIhY8L3ooD4zY4cFfH0k/uVUUH1hSOoUWG/Mo9kqBhtqZGhQikRwWujQpCiQvZbRzSoKJc2555EBfsxVMj/qFiaRMXSLjUDR6g4EqOiSSWkkhoVQIqKSIjoQVTk6NbyPVTIx1DxQIbLboOvRkW3OY6nuMZTu5MWFQe9EhVNCgRNULhCBZyNwTzF8gwqMIc2xbIwCPdQ8b4OFTZJhKS5blZ/d/stKuALVECb5vLytfPI5uw0rJ1Dy6nGRVSkqVyLIpOn65Klb2uTybAeFXAaJUudp5On6V6ShLX/kU9z+knmtv4f80MDmcNDA1fs2EPo6tgD+BV2cKPusqq2ANhWOGQLBzfauJxP/n5D+Kfz5d7hmdzF4Zn8jkH979bjP7d1/AeSFDDPI2h78QAAAABJRU5ErkJggg==")

BG = "#000000"
WHITE = "#f3f5f7"
STATUS_RGB = ("#37d46a", "#ffd23a", "#ff4a3d")      # zielony / żółty / czerwony (wskaźnik)

COLORS = {   # kolor LED: (jasny, przygaszony)
    "amber": ("#ffa31a", "#c47a10"), "green": ("#3dff6a", "#22a845"),
    "red": ("#ff3b30", "#b3261e"), "white": ("#f5f5f5", "#a8a8a8"),
    "blue": ("#4db2ff", "#2f78b3"), "yellow": ("#ffe14a", "#b39a2d"),
}
COLOR_PL = {"amber": "bursztynowy", "green": "zielony", "red": "czerwony",
            "white": "biały", "blue": "niebieski", "yellow": "żółty"}
GRID_PL = {"off": "brak", "faint": "delikatna", "visible": "wyraźna"}
GRID_LEVEL = {"off": 0.0, "faint": 0.10, "visible": 0.20}
SIZE_PX = {"S": 9, "M": 11, "L": 13}

GTFS_BASES = ["https://gtfs.ztp.krakow.pl", "http://gtfs.ztp.krakow.pl"]
FEEDS = {"T": "tram", "A": "bus", "M": "bus"}          # T – tramwaje, A – MPK, M – Mobilis
MODE_FEEDS = {"both": ["T", "A", "M"], "tram": ["T"], "bus": ["A", "M"]}
KIND_PL = {"tram": "tramwaj", "bus": "autobus"}
AIR_URL = ("https://air-quality-api.open-meteo.com/v1/air-quality"
           "?latitude=50.0614&longitude=19.9372&current=european_aqi,pm10,pm2_5"
           "&timezone=Europe%2FWarsaw")
WEATHER_URL = ("https://api.open-meteo.com/v1/forecast?latitude=50.0614&longitude=19.9372"
               "&current=temperature_2m,weather_code,wind_speed_10m&timezone=Europe%2FWarsaw")

DATA_DIR = Path.home() / ".tablica_przystankowa"
SETTINGS_FILE = DATA_DIR / "settings.json"
STOPS_FILE = DATA_DIR / "stops.json"
STOPS_VER, SCHED_VER = 2, 2
DEFAULTS = {
    "stops": ["Teatr Bagatela"], "profiles": [], "rotate": 8, "mode": "both",
    "refresh": 15, "rows": 4, "max_ahead": 180, "clock_after": 60,
    "live_only": False, "include_lines": "", "exclude_lines": "",
    "icon_mode": "data", "alerts": "relevant", "walk_min": 0,
    "led_font": "auto", "font_file": "", "text_size": "M", "color": "amber",
    "shape": "round", "grid": "faint", "brightness": 100, "night": True,
    "print_font": "", "header_size": 80, "lang": "pl",
    "animate": True, "blink": True, "scroll_long": True, "indicator": True,
    "air": True, "weather": False, "date": False, "message": "",
    "watch_lines": "", "watch_min": 3, "sound": True,
    "fullscreen": False, "ontop": False, "hide_cursor": True,
    "sleep_from": "", "sleep_to": "",
    "web": False, "web_port": 8765, "web_lan": False,
}
UA = {"User-Agent": "Mozilla/5.0 (tablica-przystankowa)"}
CTX_LAX = ssl._create_unverified_context()

# ───────────────────────── TEKSTY (PL / EN) ─────────────────────────
TEXT = {
    "pl": {
        "line": "Linia", "dest": "Przystanek docelowy", "dep": "Odjazd",
        "connecting": "Łączenie z serwerem ZTP...", "noconn": "Brak połączenia z serwerem ZTP",
        "nostop": "Nie znaleziono przystanku", "nodep": "Brak odjazdów w najbliższym czasie",
        "dl": "Pobieranie rozkładu %s: %d MB", "prep": "Przygotowanie rozkładu...",
        "prepn": "Przygotowanie rozkładu: %d mln",
        "norealtime": "Brak danych na żywo - godziny z rozkładu.",
        "air": "Stan jakości powietrza w Krakowie: %s (indeks %d, PM2.5: %.0f, PM10: %.0f ug/m3)",
        "airnone": "Stan jakości powietrza w Krakowie: brak danych",
        "aqi": ["bardzo dobry", "dobry", "umiarkowany", "dostateczny", "zły", "bardzo zły"],
        "weather": "Kraków: %d C, %s, wiatr %d km/h",
        "wmo": ["bezchmurnie", "prawie bezchmurnie", "częściowe zachmurzenie", "pochmurno",
                "mgła", "mżawka", "deszcz", "śnieg", "przelotny deszcz", "przelotny śnieg",
                "burza"],
        "days": ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"],
        "months": ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca",
                   "sierpnia", "września", "października", "listopada", "grudnia"],
        "watch": "Linia %s odjeżdża za %d min (%s)",
        "walk": "Wyjdź za %d min, aby zdążyć na linię %s", "walkgo": "Wyjdź teraz na linię %s",
        "alert": "UWAGA: ", "fallback": "Dane: ZTP Kraków",
    },
    "en": {
        "line": "Line", "dest": "Destination", "dep": "Departure",
        "connecting": "Connecting to ZTP server...", "noconn": "No connection to ZTP server",
        "nostop": "Stop not found", "nodep": "No departures soon",
        "dl": "Downloading timetable %s: %d MB", "prep": "Preparing timetable...",
        "prepn": "Preparing timetable: %d M",
        "norealtime": "No live data - scheduled times shown.",
        "air": "Air quality in Krakow: %s (index %d, PM2.5: %.0f, PM10: %.0f ug/m3)",
        "airnone": "Air quality in Krakow: no data",
        "aqi": ["very good", "good", "moderate", "poor", "bad", "very bad"],
        "weather": "Krakow: %d C, %s, wind %d km/h",
        "wmo": ["clear", "mostly clear", "partly cloudy", "overcast", "fog", "drizzle", "rain",
                "snow", "showers", "snow showers", "thunderstorm"],
        "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "months": ["January", "February", "March", "April", "May", "June", "July", "August",
                   "September", "October", "November", "December"],
        "watch": "Line %s departs in %d min (%s)",
        "walk": "Leave in %d min to catch line %s", "walkgo": "Leave now for line %s",
        "alert": "NOTICE: ", "fallback": "Data: ZTP Krakow",
    },
}

# ───────────────────── CZCIONKA WBUDOWANA 5x7 ─────────────────────
_FONT_HEX = (
    "0000000000 00005F0000 0007000700 147F147F14 242A7F2A12 2313086462 3649562050 0008070300 "
    "001C224100 0041221C00 2A1C7F1C2A 08083E0808 0080703000 0808080808 0000606000 2010080402 "
    "3E5149453E 00427F4000 7249494946 2141494D33 1814127F10 2745454539 3C4A494931 4121110907 "
    "3649494936 464949291E 0000140000 0040340000 0008142241 1414141414 0041221408 0201590906 "
    "3E415D594E 7C1211127C 7F49494936 3E41414122 7F4141413E 7F49494941 7F09090901 3E41415173 "
    "7F0808087F 00417F4100 2040413F01 7F08142241 7F40404040 7F021C027F 7F0408107F 3E4141413E "
    "7F09090906 3E4151215E 7F09192946 2649494932 03017F0103 3F4040403F 1F2040201F 3F4038403F "
    "6314081463 0304780403 6151494543 00007F4141 0204081020 41417F0000 0402010204 4040404040 "
    "0003070800 2054547840 7F28444438 3844444428 384444287F 3854545418 00087E0902 18A4A49C78 "
    "7F08040478 00447D4000 2040403D00 7F10284400 00417F4000 7C04780478 7C08040478 3844444438 "
    "FC18242418 18242418FC 7C08040408 4854545424 04043F4424 3C4040207C 1C2040201C 3C4030403C "
    "4428102844 4C9090907C 4464544C44 0008364100 00007F0000 0041360800 0804081008"
)
FONT = [bytes.fromhex(h) for h in _FONT_HEX.split()]
_ACC = {"ą": ("a", "og"), "ć": ("c", "ac"), "ę": ("e", "og"), "ł": ("l", "st"),
        "ń": ("n", "ac"), "ó": ("o", "ac"), "ś": ("s", "ac"), "ź": ("z", "ac"),
        "ż": ("z", "dt"), "Ą": ("A", "og"), "Ć": ("C", "ac"), "Ę": ("E", "og"),
        "Ł": ("L", "st"), "Ń": ("N", "ac"), "Ó": ("O", "ac"), "Ś": ("S", "ac"),
        "Ź": ("Z", "ac"), "Ż": ("Z", "dt")}
_gcache = {}


def glyph(ch):
    """Piksele znaku w komórce 5 kolumn x 9 rzędów (rząd 0 – miejsce na akcent)."""
    if ch in _gcache:
        return _gcache[ch]
    base, mark = ch, None
    if ch in _ACC:
        base, mark = _ACC[ch]
    if not 32 <= ord(base) <= 126:
        base = "?"
    px = set()
    for c, b in enumerate(FONT[ord(base) - 32]):
        for r in range(8):
            if b >> r & 1:
                px.add((c, r + 1))
    up = base.isupper()
    if mark == "ac":
        px |= {(3, 0)} if up else {(3, 0), (2, 1)}
    elif mark == "dt":
        px |= {(2, 0)} if up else {(2, 1)}
    elif mark == "og":
        px |= {(3, 8), (4, 8)}
    elif mark == "st":
        px |= {(1, 5), (2, 4)} if up else {(1, 5), (3, 3)}
    _gcache[ch] = tuple(px)
    return _gcache[ch]


WHEELCHAIR = ["..##....", "..##....", "..#.....", "..####..", "..#...#.",
              "#.#...#.", "#.#..##.", "#.####..", ".###...."]


# ───────────────────── CZCIONKI LED (rastrowe) ─────────────────────
class Face:
    """Zamienia tekst na zbiór zapalonych diod: render(text) -> (szerokość, punkty)."""
    h = 9

    def __init__(self):
        self.cache = {}

    def render(self, text):
        r = self.cache.get(text)
        if r is None:
            if len(self.cache) > 4000:
                self.cache.clear()
            r = self.cache[text] = self._render(text)
        return r


class BuiltinFace(Face):
    def __init__(self, bold=False):
        super().__init__()
        self.bold = bold

    def _render(self, text):
        pts, x = set(), 0
        for ch in text:
            for (c, r) in glyph(ch):
                pts.add((x + c, r))
                if self.bold:
                    pts.add((x + c + 1, r))
            x += 7 if self.bold else 6
        return max(x - 1, 0), tuple(pts)


class TTFFace(Face):
    def __init__(self, path, px):
        super().__init__()
        self.font = ImageFont.truetype(path, px)
        asc, desc = self.font.getmetrics()
        self.h = asc + desc

    def _render(self, text):
        if not text:
            return 0, ()
        try:
            w = int(math.ceil(self.font.getlength(text))) + 1
        except AttributeError:
            w = self.font.getsize(text)[0] + 1
        img = Image.new("1", (w, self.h), 0)
        ImageDraw.Draw(img).text((0, 0), text, font=self.font, fill=1)
        px = img.load()
        return w, tuple((x, y) for y in range(self.h) for x in range(w) if px[x, y])


_TTF_CANDIDATES = [
    ("DejaVu Sans Mono Bold", "DejaVuSansMono-Bold.ttf"), ("Consolas Bold", "consolab.ttf"),
    ("Liberation Mono Bold", "LiberationMono-Bold.ttf"), ("Menlo Bold", "Menlo.ttc"),
    ("DejaVu Sans Bold", "DejaVuSans-Bold.ttf"), ("Segoe UI Bold", "segoeuib.ttf"),
    ("Arial Bold", "arialbd.ttf"), ("Verdana Bold", "verdanab.ttf"),
    ("Tahoma Bold", "tahomabd.ttf"), ("Bahnschrift", "bahnschrift.ttf"),
    ("Liberation Sans Bold", "LiberationSans-Bold.ttf"), ("Noto Sans Bold", "NotoSans-Bold.ttf"),
    ("Ubuntu Bold", "Ubuntu-B.ttf"), ("Helvetica", "Helvetica.ttc"),
    ("DejaVu Sans Mono", "DejaVuSansMono.ttf"), ("Consolas", "consola.ttf"),
    ("Segoe UI", "segoeui.ttf"), ("Arial", "arial.ttf"), ("DejaVu Sans", "DejaVuSans.ttf"),
]
_ttf_found = None


def available_ttf():
    global _ttf_found
    if _ttf_found is None:
        _ttf_found = []
        if HAVE_PIL:
            for label, fn in _TTF_CANDIDATES:
                try:
                    ImageFont.truetype(fn, 11)
                    _ttf_found.append((label, fn))
                except Exception:
                    pass
    return _ttf_found


def make_face(s):
    px = SIZE_PX.get(s["text_size"], 11)
    choice = s["led_font"]
    try:
        if choice == "builtin":
            return BuiltinFace(False)
        if choice == "builtin_bold":
            return BuiltinFace(True)
        if choice.startswith("ttf:") and HAVE_PIL:
            return TTFFace(choice[4:], px)
        if choice == "file" and HAVE_PIL and s["font_file"]:
            return TTFFace(s["font_file"], px)
        if choice == "auto" and HAVE_PIL:
            found = available_ttf()
            if found:
                return TTFFace(found[0][1], px)
    except Exception as e:
        log("Czcionka LED: %s" % e)
    return BuiltinFace(True)


# ───────────────────────── POMOCNICZE ─────────────────────────
_log_lock = threading.Lock()
_log_last = {}


def log(msg):
    """Zapisuje komunikat do ~/.tablica_przystankowa/log.txt (i na stderr).
    Powtarzające się identyczne komunikaty są pomijane przez 5 minut."""
    now = time.time()
    if now - _log_last.get(msg, 0) < 300:
        return
    _log_last[msg] = now
    if len(_log_last) > 200:
        _log_last.clear()
    try:
        with _log_lock:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            p = DATA_DIR / "log.txt"
            if p.exists() and p.stat().st_size > 300000:
                p.replace(DATA_DIR / "log.old.txt")
            with open(p, "a", encoding="utf-8") as f:
                f.write("%s %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass
    print(msg, file=sys.stderr)


def norm(s):
    s = s.replace("ł", "l").replace("Ł", "L")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return s.lower().strip()


def base_name(name):
    """'Teatr Bagatela 02' -> 'Teatr Bagatela' (numer słupka)."""
    return re.sub(r"\s+\d{1,3}$", "", name.strip())


def pole_of(name):
    m = re.search(r"\s(\d{1,3})$", name.strip())
    return m.group(1) if m else ""


def parse_spec(spec):
    """'Teatr Bagatela|01,02' -> ('Teatr Bagatela', {'01','02'})."""
    if "|" in spec:
        name, p = spec.split("|", 1)
        return name.strip(), {x.strip() for x in p.split(",") if x.strip()}
    return spec.strip(), set()


def scale_color(hexcolor, f):
    f = max(0.0, min(1.0, f))
    r, g, b = (int(hexcolor[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % (int(r * f), int(g * f), int(b * f))


def line_set(text):
    return {t.upper() for t in re.split(r"[,;\s]+", text or "") if t}


def parse_hhmm(s):
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", s or "")
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return h * 60 + mi if h < 24 and mi < 60 else None


def in_window(a, b, now_min):
    """Czy now_min (minuty od północy) mieści się w [a, b) – także przez północ."""
    A, B = parse_hhmm(a), parse_hhmm(b)
    if A is None or B is None or A == B:
        return False
    return A <= now_min < B if A < B else (now_min >= A or now_min < B)


def wmo_group(code):
    if code in (0, 1, 2, 3):
        return code
    if code in (45, 48):
        return 4
    if 51 <= code <= 57:
        return 5
    if 61 <= code <= 67:
        return 6
    if 71 <= code <= 77:
        return 7
    if 80 <= code <= 82:
        return 8
    if code in (85, 86):
        return 9
    return 10 if code >= 95 else 3


def load_settings():
    s = json.loads(json.dumps(DEFAULTS))
    try:
        saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if "stops" not in saved and saved.get("stop_name"):
            saved["stops"] = [saved["stop_name"]]
        if "icon_mode" not in saved and "icon" in saved:
            saved["icon_mode"] = "data" if saved["icon"] else "never"
        s.update({k: v for k, v in saved.items() if k in DEFAULTS})
    except Exception:
        pass
    if not s["stops"]:
        s["stops"] = list(DEFAULTS["stops"])
    return s


def save_settings(s):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        log("Nie udało się zapisać ustawień: %s" % e)


def to_sec(t):
    h, m, s = (int(x) for x in t.strip().split(":"))
    return h * 3600 + m * 60 + s


# ───────────────────────── SIEĆ / GTFS-RT ─────────────────────────
def http_get(path, timeout=20, dest=None, progress=None):
    last = "?"
    for base in GTFS_BASES:
        for ctx in ((None, CTX_LAX) if base.startswith("https") else (None,)):
            try:
                req = urllib.request.Request(base + path, headers=UA)
                with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                    if dest is None:
                        return r.read()
                    tmp = dest.with_suffix(".part")
                    done = 0
                    with open(tmp, "wb") as f:
                        while True:
                            chunk = r.read(262144)
                            if not chunk:
                                break
                            f.write(chunk)
                            done += len(chunk)
                            if progress:
                                progress(done)
                    tmp.replace(dest)
                    return None
            except urllib.error.HTTPError as e:
                last = "HTTP %s" % e.code
                break
            except Exception as e:
                last = type(e).__name__
                ssl_problem = isinstance(e, ssl.SSLError) or isinstance(
                    getattr(e, "reason", None), ssl.SSLError)
                if not ssl_problem:
                    break
    raise RuntimeError("gtfs.ztp.krakow.pl%s: %s" % (path, last))


def _varint(b, i):
    r = s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        s += 7
        if not x & 0x80:
            return r, i


def _fields(b):
    i, n = 0, len(b)
    while i < n:
        k, i = _varint(b, i)
        f, w = k >> 3, k & 7
        if w == 0:
            v, i = _varint(b, i)
        elif w == 2:
            ln, i = _varint(b, i)
            v = b[i:i + ln]
            i += ln
        elif w == 1:
            v = b[i:i + 8]
            i += 8
        elif w == 5:
            v = b[i:i + 4]
            i += 4
        else:
            raise ValueError("zły format protobuf")
        yield f, v


def _sint(v):
    return v - (1 << 64) if v >= 1 << 63 else v


def parse_trip_updates(data):
    """FeedMessage -> {trip_id: {"date","cancel","ups":[(seq, stop_id, (t,delay), (t,delay))]}}"""
    out = {}
    for f, v in _fields(data):
        if f != 2:
            continue
        tu = None
        for f2, v2 in _fields(v):
            if f2 == 3:
                tu = v2
        if tu is None:
            continue
        trip_id, start_date, rel, ups = "", "", 0, []
        for f3, v3 in _fields(tu):
            if f3 == 1:
                for f4, v4 in _fields(v3):
                    if f4 == 1:
                        trip_id = v4.decode("utf-8", "replace")
                    elif f4 == 3:
                        start_date = v4.decode("utf-8", "replace")
                    elif f4 == 4:
                        rel = v4
            elif f3 == 2:
                seq, sid, arr, dep = None, "", (None, None), (None, None)
                for f4, v4 in _fields(v3):
                    if f4 == 1:
                        seq = v4
                    elif f4 == 4:
                        sid = v4.decode("utf-8", "replace")
                    elif f4 in (2, 3):
                        delay = tm = None
                        for f5, v5 in _fields(v4):
                            if f5 == 1:
                                delay = _sint(v5)
                            elif f5 == 2:
                                tm = _sint(v5)
                        if f4 == 2:
                            arr = (tm, delay)
                        else:
                            dep = (tm, delay)
                ups.append((seq, sid, arr, dep))
        if trip_id:
            out[trip_id] = {"date": start_date, "cancel": rel == 3, "ups": ups}
    return out


def _translated(b):
    best = ""
    for f, v in _fields(b):
        if f == 1:
            text, lang = "", ""
            for f2, v2 in _fields(v):
                if f2 == 1:
                    text = v2.decode("utf-8", "replace")
                elif f2 == 2:
                    lang = v2.decode("utf-8", "replace")
            if text and (not best or lang.lower().startswith("pl")):
                best = text
    return best


def parse_alerts(data):
    """FeedMessage z ServiceAlerts -> lista {"periods","routes","stops","header","desc"}."""
    out = []
    for f, v in _fields(data):
        if f != 2:
            continue
        alert = None
        for f2, v2 in _fields(v):
            if f2 == 5:
                alert = v2
        if alert is None:
            continue
        a = {"periods": [], "routes": set(), "stops": set(), "header": "", "desc": ""}
        for f3, v3 in _fields(alert):
            if f3 == 1:
                st = en = 0
                for f4, v4 in _fields(v3):
                    if f4 == 1:
                        st = v4
                    elif f4 == 2:
                        en = v4
                a["periods"].append((st, en))
            elif f3 == 5:
                for f4, v4 in _fields(v3):
                    if f4 == 2:
                        a["routes"].add(v4.decode("utf-8", "replace"))
                    elif f4 == 5:
                        a["stops"].add(v4.decode("utf-8", "replace"))
            elif f3 == 10:
                a["header"] = _translated(v3)
            elif f3 == 11:
                a["desc"] = _translated(v3)
        out.append(a)
    return out


def alert_active(a, now):
    if not a["periods"]:
        return True
    return any((s == 0 or s <= now) and (e == 0 or now <= e) for s, e in a["periods"])


def realtime_time(rt, trip_id, d_int, sched_t, seq, stop_id):
    """Zwraca (czas, na_żywo) albo None, jeśli kurs odwołany."""
    tu = rt.get(trip_id)
    if not tu or (tu["date"] and tu["date"] != str(d_int)):
        return sched_t, False
    if tu["cancel"]:
        return None
    prev = None
    for (s, sid, arr, dep) in tu["ups"]:
        delay = dep[1] if dep[1] is not None else arr[1]
        ev_t = dep[0] or arr[0]
        if sid == stop_id or (s is not None and s == seq):
            if ev_t:
                return ev_t, True
            if delay is not None:
                return sched_t + delay, True
        if s is not None and s <= seq and delay is not None:
            prev = delay
    if prev is not None:
        return sched_t + prev, True
    return sched_t, False


# ═════════════════════════ RDZEŃ (bez GUI) ═════════════════════════
class Core:
    """Dane, układ tablicy i składanie obrazu – wspólne dla okna i strony WWW."""

    def __init__(self, stops_override=None):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.first_run = not SETTINGS_FILE.exists()    # pierwsze uruchomienie → kreator
        self.cli_stops = bool(stops_override)
        self.s = load_settings()
        if stops_override:
            self.s["stops"] = list(stops_override)
        self.stops = []              # (nazwa bazowa, stop_id, feed, słupek)
        self.stops_retry = 0.0
        self.infos = {}
        self.st = {}                 # klucz -> {"deps","err","display","feeds"}
        self.sched = {}              # (nazwa_norm, feed) -> rozkład
        self.rebuilding = set()
        self.alerts = {}
        self.rt_ok = True
        self.progress = ""
        self.air_text = ""
        self.weather_text = ""
        self.next_air = self.next_weather = 0.0
        self.stop_idx, self.rot_t, self.paused = 0, time.time(), False
        self.reveal_start, self._view_key = time.time(), None
        self.notified, self.watch_msg, self.pending_bell = set(), ("", 0.0), False
        self.wake = threading.Event()
        self.web, self.web_error = None, ""
        self.ticker_for, self.ticker_cols = None, []
        self.face = make_face(self.s)
        self.update_colors()
        self.compute_layout()

    # ── teksty ──
    def T(self, key):
        return TEXT.get(self.s["lang"], TEXT["pl"])[key]

    # ── kolory i układ ──
    def update_colors(self):
        main, dim = COLORS.get(self.s["color"], COLORS["amber"])
        f = self.s["brightness"] / 100.0
        if self.s["night"]:
            h = datetime.now().hour
            if h >= 22 or h < 6:
                f *= 0.45
        self.pal = [scale_color(main, f), scale_color(dim, f)] + [
            scale_color(c, f) for c in STATUS_RGB]
        lvl = GRID_LEVEL[self.s["grid"]]
        self.c_unlit = scale_color(main, lvl) if lvl else BG

    def compute_layout(self):
        f = self.face
        w = lambda t: f.render(t)[0]
        self.pitch = f.h + 4
        self.line_w = max(w("888"), w("N88"))
        self.dep_w = max(w("88 min"), w("<1 min"), w("88:88"))
        self.clock_w = w("88:88")
        avg = w("abcdefghijklmnopqrstuvwxyz") / 26.0
        icon_w = 0 if self.s["icon_mode"] == "never" else 8
        m = 2
        self.x_line_r = m + self.line_w
        self.x_dest = self.x_line_r + 6
        self.dest_w = int(avg * 17)
        self.x_icon = self.x_dest + self.dest_w + 4
        self.gw = self.x_icon + (icon_w + 4 if icon_w else 0) + self.dep_w + m
        self.x_dep_r = self.gw - m
        self.rows = max(2, min(6, int(self.s["rows"])))
        self.y_foot = 2 + self.rows * self.pitch + 2
        self.gh = self.y_foot + f.h + 2
        self.ind_x = self.x_dep_r - self.clock_w - 7
        self.tick_vw = max(20, self.ind_x - 6)

    def fit_text(self, text, maxw):
        r = self.face.render
        if r(text)[0] <= maxw:
            return text
        while len(text) > 1:
            text = text[:-1]
            cand = text.rstrip() + "."
            if r(cand)[0] <= maxw:
                return cand
        return text

    def wrap_led(self, text, maxw):
        r = self.face.render
        lines, cur = [], ""
        for word in text.split(" "):
            cand = (cur + " " + word).strip()
            if r(cand)[0] <= maxw:
                cur = cand
                continue
            if cur:
                lines.append(cur)
            cur = word
            while len(cur) > 1 and r(cur)[0] > maxw:
                i = len(cur) - 1
                while i > 1 and r(cur[:i])[0] > maxw:
                    i -= 1
                lines.append(cur[:i])
                cur = cur[i:]
        if cur:
            lines.append(cur)
        return lines

    def text_leds(self, x, y, text, c, align="l"):
        w, pts = self.face.render(text)
        if align == "r":
            x -= w
        elif align == "c":
            x -= w // 2
        return [(x + px, y + py, c) for (px, py) in pts]

    def cols_of(self, text):
        w, pts = self.face.render(text)
        cols = [[] for _ in range(w + 1)]
        for (x, y) in pts:
            cols[x].append(y)
        return cols

    # ── wybór przystanków (profile godzinowe) ──
    def active_specs(self, dt=None):
        dt = dt or datetime.now()
        nowm = dt.hour * 60 + dt.minute
        for p in self.s["profiles"]:
            if not p.get("enabled", True) or not p.get("stops"):
                continue
            if dt.weekday() not in p.get("days", list(range(7))):
                continue
            allday = not p.get("from") and not p.get("to")
            if allday or in_window(p.get("from", ""), p.get("to", ""), nowm):
                return list(p["stops"]), p.get("name", "")
        return list(self.s["stops"]), ""

    def all_specs(self):
        specs = list(self.s["stops"])
        for p in self.s["profiles"]:
            for sp in p.get("stops", []):
                if sp not in specs:
                    specs.append(sp)
        return specs

    # ── logika wywoływana cyklicznie przez okno / tryb headless ──
    def tick_logic(self, now):
        specs, _ = self.active_specs()
        n = len(specs)
        if n > 1 and not self.paused and now - self.rot_t >= max(3, int(self.s["rotate"])):
            self.stop_idx = (self.stop_idx + 1) % n
            self.rot_t = now
        key = (tuple(specs), self.stop_idx % n)
        if key != self._view_key:
            self._view_key = key
            self.reveal_start = now
        self.check_watch(now, specs)

    def check_watch(self, now, specs):
        watch = line_set(self.s["watch_lines"])
        if not watch:
            return
        lim = int(self.s["watch_min"]) * 60
        for spec in specs:
            st = self.st.get(norm(spec), {})
            for dep in st.get("deps", []):
                sec = dep["t"] - now
                if dep["line"].upper() in watch and dep["live"] and 0 <= sec <= lim:
                    k = (dep.get("trip"), date.today().toordinal())
                    if k in self.notified:
                        continue
                    if len(self.notified) > 500:
                        self.notified.clear()
                    self.notified.add(k)
                    self.watch_msg = (self.T("watch") % (
                        dep["line"], max(1, round(sec / 60)), st.get("display", spec)), now + 30)
                    if self.s["sound"]:
                        self.pending_bell = True

    def pop_bell(self):
        b, self.pending_bell = self.pending_bell, False
        return b

    def step_stop(self, delta):
        specs, _ = self.active_specs()
        if len(specs) > 1:
            self.stop_idx = (self.stop_idx + delta) % len(specs)
            self.rot_t = time.time()

    # ── widok (dane do wyświetlenia) ──
    def fmt_dep(self, dep, now):
        sec = dep["t"] - now
        if dep["live"] and sec < int(self.s["clock_after"]) * 60:
            return "<1 min" if sec < 60 else "%d min" % round(sec / 60)
        return time.strftime("%H:%M", time.localtime(dep["t"]))

    def compute_view(self, now):
        dt = datetime.now()
        if in_window(self.s["sleep_from"], self.s["sleep_to"], dt.hour * 60 + dt.minute):
            return {"sleep": True}
        specs, pname = self.active_specs(dt)
        n = len(specs)
        idx = self.stop_idx % n
        name, poles = parse_spec(specs[idx])
        st = self.st.get(norm(specs[idx]), {})
        title = st.get("display", name)
        if poles:
            title += " " + "/".join(sorted(poles))
        counter = ("%s %d/%d" % (pname, idx + 1, n)).strip() if n > 1 else pname
        walk = int(self.s["walk_min"]) * 60
        limit = int((now - self.reveal_start) / 0.15) + 1 if self.s["animate"] else 99
        rows = []
        for dep in st.get("deps", []):
            sec = dep["t"] - now
            if sec < -20:
                continue
            txt = self.fmt_dep(dep, now)
            rows.append({"line": dep["line"][:3], "dest": dep["dest"], "dep": txt,
                         "dim": bool(walk and sec < walk),
                         "blink": bool(self.s["blink"] and txt == "<1 min"),
                         "wc": bool(dep.get("wc", True))})
            if len(rows) == self.rows:
                break
        have = bool(rows)
        status, detail = [], ""
        if not have:
            if self.progress:
                status = [self.progress]
            elif st.get("err") or (not self.stops and self.st.get("_", {}).get("err")):
                status = [self.T("noconn")]
                detail = st.get("err") or self.st["_"]["err"]
            elif self.stops and st.get("feeds") == []:
                status = [self.T("nostop")]
            elif not st:
                status = [self.T("connecting")]
            else:
                status = [self.T("nodep")]
        ind = None
        if self.s["indicator"]:
            if st.get("err") or (not self.stops and self.st.get("_", {}).get("err")):
                ind = 2
            elif not self.rt_ok or not st:
                ind = 1
            else:
                ind = 0
        return {"sleep": False, "title": title, "counter": counter, "rows": rows[:limit],
                "status": status, "detail": detail, "clock": dt.strftime("%H:%M"),
                "indicator": ind}

    @staticmethod
    def view_sig(v):
        if v.get("sleep"):
            return ("sleep",)
        return (v["title"], v["counter"],
                tuple((r["line"], r["dest"], r["dep"], r["dim"], r["blink"], r["wc"])
                      for r in v["rows"]),
                tuple(v["status"]), v["detail"], v["clock"], v["indicator"])

    # ── składanie obrazu: lista zapalonych diod ──
    def compose(self, v):
        fr = {"gw": self.gw, "gh": self.gh, "leds": [], "blink": [], "scroll": [],
              "sleep": bool(v.get("sleep"))}
        if fr["sleep"]:
            return fr
        fr["title"], fr["counter"] = v["title"], v["counter"]
        b1, b2, b3 = 1, self.x_dest - 3, self.x_dep_r - self.dep_w - 3
        fr["bars"] = [b1, b2, b3]
        fr["labels"] = [self.T("line"), self.T("dest"), self.T("dep")]
        leds = fr["leds"]
        for i, row in enumerate(v["rows"]):
            y = 2 + i * self.pitch
            c = 1 if row["dim"] else 0
            leds += self.text_leds(self.x_line_r, y, self.fit_text(row["line"], self.line_w),
                                   c, "r")
            dest = row["dest"]
            if self.s["scroll_long"] and self.face.render(dest)[0] > self.dest_w:
                fr["scroll"].append({"y": y, "x": self.x_dest, "w": self.dest_w, "c": c,
                                     "cols": self.cols_of(dest)})
            else:
                leds += self.text_leds(self.x_dest, y, self.fit_text(dest, self.dest_w), c)
            if self.s["icon_mode"] != "never" and row["wc"]:
                yy = y + max((self.face.h - 9) // 2, 0)
                for r, rs in enumerate(WHEELCHAIR):
                    for cc, ch in enumerate(rs):
                        if ch == "#":
                            leds.append((self.x_icon + cc, yy + r, c))
            dep = self.text_leds(self.x_dep_r, y, row["dep"], c, "r")
            (fr["blink"] if row["blink"] else leds).extend(dep)
        msg = [(t, 0) for s_ in v["status"] for t in self.wrap_led(s_, self.gw - 6)]
        if v["detail"]:
            msg += [(t, 1) for t in self.wrap_led(v["detail"], self.gw - 6)]
        msg = msg[:self.rows]
        first = max(0, (self.rows - len(msg)) // 2)
        for i, (t, c) in enumerate(msg):
            leds += self.text_leds(self.gw // 2, 2 + (first + i) * self.pitch, t, c, "c")
        leds += self.text_leds(self.x_dep_r, self.y_foot, v["clock"], 0, "r")
        if v["indicator"] is not None:
            iy = self.y_foot + max((self.face.h - 3) // 2, 0)
            for dx in range(3):
                for dy in range(3):
                    leds.append((self.ind_x + dx, iy + dy, 2 + v["indicator"]))
        return fr

    # ── pasek na dole ──
    def date_text(self, dt):
        return "%s, %d %s" % (self.T("days")[dt.weekday()], dt.day, self.T("months")[dt.month - 1])

    def ticker_text(self, now):
        parts = []
        specs, _ = self.active_specs()
        spec = specs[self.stop_idx % len(specs)]
        key = norm(spec)
        msg, until = self.watch_msg
        if msg and now < until:
            parts.append(msg)
        walk = int(self.s["walk_min"])
        if walk > 0:
            for dep in self.st.get(key, {}).get("deps", []):
                left = (dep["t"] - now) / 60.0 - walk
                if left >= 0:
                    if left <= 5:
                        parts.append(self.T("walkgo") % dep["line"] if left < 1
                                     else self.T("walk") % (int(left), dep["line"]))
                    break
        for a in self.alerts.get(key, [])[:3]:
            parts.append(self.T("alert") + a)
        if self.s["message"].strip():
            parts.append(self.s["message"].strip())
        if not self.rt_ok:
            parts.append(self.T("norealtime"))
        if self.s["date"]:
            parts.append(self.date_text(datetime.now()))
        if self.s["weather"] and self.weather_text:
            parts.append(self.weather_text)
        if self.s["air"]:
            parts.append(self.air_text or self.T("airnone"))
        text = "   ".join(p.strip() for p in parts if p.strip())
        return (text or self.T("fallback")) + "   "

    def ticker(self, now):
        text = self.ticker_text(now)
        if text != self.ticker_for:
            self.ticker_for = text
            self.ticker_cols = self.cols_of(text)
        return self.ticker_cols

    # ── ramka dla przeglądarki ──
    def web_frame(self):
        now = time.time()
        fr = self.compose(self.compute_view(now))
        fr.update({"pal": self.pal, "unlit": self.c_unlit, "shape": self.s["shape"],
                   "header": int(self.s["header_size"]),
                   "ticker": {"cols": self.ticker(now), "x0": 2, "y": self.y_foot,
                              "vw": self.tick_vw, "c": 1}})
        return fr

    # ───────────── wątek roboczy ─────────────
    def start(self):
        threading.Thread(target=self.worker, daemon=True).start()
        self.restart_web()

    def worker(self):
        while True:
            try:
                self.work_once()
            except Exception as e:
                self.progress = ""
                log("Błąd: %s" % e)
            self.wake.wait(max(10, int(self.s["refresh"])))
            self.wake.clear()

    def work_once(self):
        if not self.stops and time.time() >= self.stops_retry:
            self.load_stops()
        if self.stops:
            self.update_all()
        now = time.time()
        if self.s["air"] and now >= self.next_air:
            try:
                self.fetch_air()
                self.next_air = now + 600
            except Exception as e:
                log("Powietrze: %s" % e)
                self.next_air = now + 120
        if (self.s["weather"]) and now >= self.next_weather:
            try:
                self.fetch_weather()
                self.next_weather = now + 900
            except Exception as e:
                log("Pogoda: %s" % e)
                self.next_weather = now + 180

    # ── pliki GTFS ──
    def zip_path(self, feed):
        return DATA_DIR / ("GTFS_KRK_%s.zip" % feed)

    def ensure_zip(self, feed):
        p = self.zip_path(feed)
        if p.exists() and time.time() - p.stat().st_mtime < 86400:
            return p
        try:
            def prog(n):
                self.progress = self.T("dl") % (feed, n // 1048576)
            http_get("/GTFS_KRK_%s.zip" % feed, timeout=60, dest=p, progress=prog)
        except Exception:
            if not p.exists():
                raise
        finally:
            self.progress = ""
        return p

    @staticmethod
    def read_csv(zf, name):
        with zf.open(name) as raw:
            yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))

    def load_stops(self):
        try:
            cached = json.loads(STOPS_FILE.read_text(encoding="utf-8"))
            if (cached.get("v") == STOPS_VER and time.time() - cached["t"] < 7 * 86400
                    and cached["stops"]):
                self.stops = [tuple(x) for x in cached["stops"]]
                return
        except Exception:
            pass
        stops, errs = [], []
        for feed in FEEDS:
            try:
                zf = zipfile.ZipFile(self.ensure_zip(feed))
                for r in self.read_csv(zf, "stops.txt"):
                    if (r.get("location_type") or "0") in ("0", "") and r.get("stop_name"):
                        stops.append((base_name(r["stop_name"]), r["stop_id"], feed,
                                      pole_of(r["stop_name"])))
            except Exception as e:
                errs.append(str(e))
                log("Lista przystanków %s: %s" % (feed, e))
        if stops:
            self.stops = stops
            if not errs:
                STOPS_FILE.write_text(json.dumps({"v": STOPS_VER, "t": time.time(),
                                                  "stops": stops}), encoding="utf-8")
            else:
                self.stops_retry = time.time() + 60
        else:
            self.st["_"] = {"err": errs[0] if errs else "brak danych o przystankach"}
            self.stops_retry = time.time() + 30

    # ── rozkład dla przystanku (budowany raz, zapisywany na dysku) ──
    def sched_file(self, base, feed):
        return DATA_DIR / ("sched_%s_%s.json" % (re.sub(r"\W+", "_", base), feed))

    def get_schedule(self, base, feed):
        if (base, feed) in self.sched:
            return self.sched[(base, feed)]
        data = None
        try:
            data = json.loads(self.sched_file(base, feed).read_text(encoding="utf-8"))
        except Exception:
            pass
        if data is None:
            data = self.build_schedule(feed, base)
        elif ((time.time() - data["built"] > 86400 or data.get("v") != SCHED_VER)
              and (base, feed) not in self.rebuilding):
            self.rebuilding.add((base, feed))
            threading.Thread(target=self.rebuild_bg, args=(feed, base), daemon=True).start()
        self.sched[(base, feed)] = data
        return data

    def rebuild_bg(self, feed, base):
        try:
            self.sched[(base, feed)] = self.build_schedule(feed, base, quiet=True)
        except Exception as e:
            log("Odświeżanie rozkładu: %s" % e)
        finally:
            self.rebuilding.discard((base, feed))

    def build_schedule(self, feed, base, quiet=False):
        say = (lambda m: None) if quiet else (lambda m: setattr(self, "progress", m))
        say(self.T("prep"))
        try:
            zf = zipfile.ZipFile(self.ensure_zip(feed))
            ids = {r["stop_id"] for r in self.read_csv(zf, "stops.txt")
                   if norm(base_name(r["stop_name"])) == base}
            rows, n = [], 0
            with zf.open("stop_times.txt") as raw:
                it = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
                head = it.readline().strip().split(",")
                i_trip, i_stop = head.index("trip_id"), head.index("stop_id")
                i_dep = head.index("departure_time") if "departure_time" in head else None
                i_arr = head.index("arrival_time") if "arrival_time" in head else None
                i_seq = head.index("stop_sequence")
                for line in it:
                    n += 1
                    if n % 400000 == 0:
                        say(self.T("prepn") % (n // 1000000))
                    p = line.rstrip("\r\n").split(",")
                    if p[i_stop].strip('"') in ids:
                        t = p[i_dep] if i_dep is not None and p[i_dep] else p[i_arr]
                        rows.append((p[i_trip].strip('"'), to_sec(t.strip('"')),
                                     p[i_stop].strip('"'), int(p[i_seq].strip('"'))))
            need = {r[0] for r in rows}
            trips = {}
            for r in self.read_csv(zf, "trips.txt"):
                if r["trip_id"] in need:
                    try:
                        wc = int(r.get("wheelchair_accessible") or 0)
                    except ValueError:
                        wc = 0
                    trips[r["trip_id"]] = (r["route_id"], r["service_id"],
                                           r.get("trip_headsign", "") or "", wc)
            routes = {r["route_id"]: r.get("route_short_name") or r["route_id"]
                      for r in self.read_csv(zf, "routes.txt")}
            services = {v[1] for v in trips.values()}
            cal, dates = {}, {}
            if "calendar.txt" in zf.namelist():
                for r in self.read_csv(zf, "calendar.txt"):
                    if r["service_id"] in services:
                        cal[r["service_id"]] = {
                            "days": [int(r[k]) for k in ("monday", "tuesday", "wednesday",
                                                         "thursday", "friday", "saturday",
                                                         "sunday")],
                            "start": int(r["start_date"]), "end": int(r["end_date"])}
            if "calendar_dates.txt" in zf.namelist():
                for r in self.read_csv(zf, "calendar_dates.txt"):
                    if r["service_id"] in services:
                        e = dates.setdefault(r["service_id"], {"add": [], "rem": []})
                        e["add" if r["exception_type"] == "1" else "rem"].append(
                            int(r["date"]))
            entries, used = [], {}
            for trip_id, dep, stop_id, seq in rows:
                if trip_id in trips:
                    rid, sid, head, wc = trips[trip_id]
                    used[rid] = routes.get(rid, rid)
                    entries.append([trip_id, dep, stop_id, seq, routes.get(rid, rid),
                                    head, sid, wc])
            data = {"v": SCHED_VER, "built": time.time(), "entries": entries, "cal": cal,
                    "dates": dates, "routes": used,
                    "wc_info": any(e[7] in (1, 2) for e in entries)}
            self.sched_file(base, feed).write_text(json.dumps(data), encoding="utf-8")
            return data
        finally:
            if not quiet:
                self.progress = ""

    @staticmethod
    def service_active(data, sid, d):
        n = int(d.strftime("%Y%m%d"))
        ok = False
        cal = data["cal"].get(sid)
        if cal and cal["start"] <= n <= cal["end"] and cal["days"][d.weekday()]:
            ok = True
        ex = data["dates"].get(sid)
        if ex:
            if n in ex["add"]:
                ok = True
            if n in ex["rem"]:
                ok = False
        return ok

    def fetch_rt(self, feed):
        last = None
        for _ in range(3):           # serwer ZTP czasem zwraca pusty plik
            try:
                raw = http_get("/TripUpdates_%s.pb" % feed, timeout=12)
                if len(raw) > 20:
                    return parse_trip_updates(raw)
                last = "pusty plik"
            except Exception as e:
                last = str(e)
            time.sleep(1)
        raise RuntimeError(last)

    def get_alerts(self, feed):
        """Utrudnienia (ServiceAlerts): odświeżane co minutę; przy błędzie ponowna próba po 10 min."""
        cache = self.__dict__.setdefault("_alert_cache", {})
        ts, data = cache.get(feed, (0.0, []))
        if time.time() < ts:
            return data
        try:
            data = parse_alerts(http_get("/ServiceAlerts_%s.pb" % feed, timeout=12))
            cache[feed] = (time.time() + 60, data)
        except Exception as e:
            log("Utrudnienia %s: %s (kolejna próba za 10 min)" % (feed, e))
            data = []
            cache[feed] = (time.time() + 600, data)
        return data

    def update_all(self):
        allowed = MODE_FEEDS.get(self.s["mode"], MODE_FEEDS["both"])
        infos = {}
        for spec in self.all_specs():
            name, poles = parse_spec(spec)
            base = norm(name)
            feeds, shown, ids = [], None, {}
            for (n, sid, feed, pole) in self.stops:
                if feed in allowed and norm(n) == base and (not poles or pole in poles):
                    if feed not in feeds:
                        feeds.append(feed)
                    ids.setdefault(feed, set()).add(sid)
                    shown = shown or n
            infos[norm(spec)] = {"spec": spec, "base": base, "feeds": feeds, "ids": ids,
                                 "display": shown or name}
        self.infos = infos
        active = [norm(s) for s in self.active_specs()[0]]
        order = [k for k in active if k in infos] + [k for k in infos if k not in active]

        scheds, errs = {}, {}
        for key in order:                                  # 1) rozkłady
            info = infos[key]
            for feed in info["feeds"]:
                try:
                    scheds[(info["base"], feed)] = self.get_schedule(info["base"], feed)
                except Exception as e:
                    errs[key] = str(e)
                    log("Rozkład %s/%s: %s" % (info["base"], feed, e))
        need = {f for i in infos.values() for f in i["feeds"]}
        rt, fails, alerts = {}, 0, {}
        for feed in need:                                  # 2) dane na żywo i utrudnienia
            try:
                rt[feed] = self.fetch_rt(feed)
            except Exception as e:
                rt[feed] = {}
                fails += 1
                log("GTFS-RT %s: %s" % (feed, e))
            if self.s["alerts"] != "off":
                alerts[feed] = self.get_alerts(feed)
        self.rt_ok = (fails < len(need)) if need else True
        now = time.time()
        for key in order:                                  # 3) odjazdy
            info = infos[key]
            mine = {f: scheds[(info["base"], f)] for f in info["feeds"]
                    if (info["base"], f) in scheds}
            deps = self.compute_stop(mine, info, rt, now) if mine else []
            err = errs.get(key, "") if not deps else ""
            old = self.st.get(key, {})
            if err and old.get("deps"):
                deps, err = old["deps"], ""
            self.st[key] = {"deps": deps, "err": err, "display": info["display"],
                            "feeds": info["feeds"]}
            self.alerts[key] = self.relevant_alerts(info, mine, alerts, now)

    def relevant_alerts(self, info, scheds, alerts, now):
        mode, out = self.s["alerts"], []
        if mode == "off":
            return out
        for feed, lst in alerts.items():
            if feed not in info["feeds"]:
                continue
            data = scheds.get(feed)
            rmap = (data or {}).get("routes", {})
            lines = {str(e[4]).upper() for e in data["entries"]} if data else set()
            ids = info["ids"].get(feed, set())
            for a in lst:
                if not alert_active(a, now):
                    continue
                text = (a["header"] or a["desc"]).strip()
                if not text:
                    continue
                if mode == "relevant":
                    hit = bool(a["stops"] & ids) or any(
                        rmap.get(r) and rmap[r].upper() in lines for r in a["routes"])
                    if not hit:
                        continue
                if text[:240] not in out:
                    out.append(text[:240])
        return out[:4]

    def compute_stop(self, scheds, info, rt, now):
        today = date.today()
        horizon = min(int(self.s["max_ahead"]), 360) * 60
        inc, exc = line_set(self.s["include_lines"]), line_set(self.s["exclude_lines"])
        live_only, icon_mode = bool(self.s["live_only"]), self.s["icon_mode"]
        out = []
        for feed, data in scheds.items():
            rtf = rt.get(feed, {})
            ids = info["ids"].get(feed)
            for dd in (today - timedelta(days=1), today, today + timedelta(days=1)):
                midnight = datetime.combine(dd, datetime.min.time()).timestamp()
                d_int = int(dd.strftime("%Y%m%d"))
                for e in data["entries"]:
                    trip_id, dep, stop_id, seq, line, head, sid = e[:7]
                    if ids is not None and stop_id not in ids:
                        continue
                    sched_t = midnight + dep
                    if not now - 600 <= sched_t <= now + horizon + 1800:
                        continue
                    L = str(line).upper()
                    if (inc and L not in inc) or L in exc:
                        continue
                    if not self.service_active(data, sid, dd):
                        continue
                    res = realtime_time(rtf, trip_id, d_int, sched_t, seq, stop_id)
                    if res is None:
                        continue
                    t, live = res
                    if live_only and not live:
                        continue
                    if not now - 30 <= t <= now + horizon:
                        continue
                    wcv = e[7] if len(e) > 7 else 0
                    if icon_mode == "always":
                        wc = True
                    elif icon_mode == "never":
                        wc = False
                    else:
                        wc = (wcv == 1) if data.get("wc_info") else True
                    out.append({"line": str(line), "dest": head.strip(), "t": t,
                                "live": live, "wc": wc, "trip": trip_id})
        out.sort(key=lambda x: x["t"])
        return out

    def fetch_air(self):
        req = urllib.request.Request(AIR_URL, headers=UA)
        with urllib.request.urlopen(req, timeout=10) as r:
            cur = json.loads(r.read().decode("utf-8"))["current"]
        aqi, pm25, pm10 = cur.get("european_aqi"), cur.get("pm2_5"), cur.get("pm10")
        if aqi is None:
            raise RuntimeError("brak indeksu")
        cats = self.T("aqi")
        idx = 0 if aqi <= 20 else 1 if aqi <= 40 else 2 if aqi <= 60 else 3 if aqi <= 80 \
            else 4 if aqi <= 100 else 5
        self.air_text = self.T("air") % (cats[idx], round(aqi), pm25 or 0, pm10 or 0)

    def fetch_weather(self):
        req = urllib.request.Request(WEATHER_URL, headers=UA)
        with urllib.request.urlopen(req, timeout=10) as r:
            cur = json.loads(r.read().decode("utf-8"))["current"]
        desc = self.T("wmo")[wmo_group(int(cur.get("weather_code", 3)))]
        self.weather_text = self.T("weather") % (round(cur["temperature_2m"]), desc,
                                                 round(cur.get("wind_speed_10m", 0)))

    # ── zmiana ustawień ──
    def apply_settings(self):
        save_settings(self.s)
        self.face = make_face(self.s)
        self.update_colors()
        self.compute_layout()
        self.stop_idx, self.rot_t = 0, time.time()
        self.ticker_for = None
        self.next_air = self.next_weather = 0.0
        self.restart_web()
        self.wake.set()

    def restart_web(self):
        if self.web is not None:
            try:
                self.web.stop()
            except Exception:
                pass
            self.web = None
        self.web_error = ""
        if self.s["web"]:
            try:
                self.web = WebServer(self, "0.0.0.0" if self.s["web_lan"] else "127.0.0.1",
                                     int(self.s["web_port"]))
                self.web.start()
                log("Strona WWW: http://%s:%s/" % (
                    "0.0.0.0" if self.s["web_lan"] else "127.0.0.1", self.s["web_port"]))
            except Exception as e:
                self.web = None
                self.web_error = str(e)
                log("Nie udało się uruchomić serwera WWW: %s" % e)


# ═════════════════════════ STRONA W PRZEGLĄDARCE ═════════════════════════
WEB_HTML = r"""<!doctype html><html lang="pl"><head><meta charset="utf-8">
<title>Tablica przystankowa</title><meta name="viewport" content="width=device-width,initial-scale=1">
<style>html,body{margin:0;height:100%;background:#000;overflow:hidden}
canvas{display:block;width:100vw;height:100vh;cursor:none}</style></head>
<body><canvas id="c"></canvas><script>
const cv=document.getElementById('c'),ctx=cv.getContext('2d');
const layer=document.createElement('canvas'),lx=layer.getContext('2d');
const bgc=document.createElement('canvas'),bx=bgc.getContext('2d');
let F=null,dirty=true,bgKey='',tk=0,tOff=0;
function resize(){cv.width=innerWidth*devicePixelRatio;cv.height=innerHeight*devicePixelRatio;
 layer.width=bgc.width=cv.width;layer.height=bgc.height=cv.height;dirty=true;bgKey='';}
addEventListener('resize',resize);resize();
document.addEventListener('dblclick',()=>{document.fullscreenElement?document.exitFullscreen():
 document.documentElement.requestFullscreen()});
async function poll(){try{const r=await fetch('/frame',{cache:'no-store'});F=await r.json();dirty=true;}
 catch(e){}setTimeout(poll,1000);}poll();
function geom(){const W=cv.width,H=cv.height;
 const d=Math.max(2,Math.floor(Math.min(W*0.94/F.gw,H*0.64/F.gh)));
 return {W,H,d,ox:Math.floor((W-F.gw*d)/2),oy:H-F.gh*d-Math.floor(H*0.03)};}
function dot(c,g,x,y,col){const d=g.d,gp=Math.max(1,Math.floor(d/5)),s=d-gp,X=g.ox+x*d,Y=g.oy+y*d;
 c.fillStyle=col;if(F.shape==='round'){c.beginPath();c.arc(X+s/2,Y+s/2,s/2,0,6.2832);c.fill();}
 else c.fillRect(X,Y,s,s);}
const FAM='"Segoe UI","Helvetica Neue",Helvetica,Arial,sans-serif';
function fit(c,text,px,maxw,w){while(px>9){c.font=w+' '+px+'px '+FAM;
 if(c.measureText(text).width<=maxw)break;px--;}return px;}
function buildBg(g){const key=[g.W,g.H,g.d,F.gw,F.gh,F.unlit,F.shape].join();if(key===bgKey)return;bgKey=key;
 bx.clearRect(0,0,g.W,g.H);if(F.unlit==='#000000')return;
 for(let y=0;y<F.gh;y++)for(let x=0;x<F.gw;x++)dot(bx,g,x,y,F.unlit);}
function buildLayer(g){lx.clearRect(0,0,g.W,g.H);const d=g.d,oy=g.oy,ox=g.ox;
 let cpx=Math.max(9,Math.floor(oy*0.16));lx.font=cpx+'px '+FAM;
 const cw=F.counter?lx.measureText(F.counter).width+3*d:0,maxw=F.gw*d-4*d-cw;
 let npx=fit(lx,F.title,Math.max(11,Math.floor(oy*0.40*Math.max(50,Math.min(120,F.header))/100)),maxw,'bold');
 lx.font='bold '+npx+'px '+FAM;let t=F.title;
 if(lx.measureText(t).width>maxw){while(t.length>1&&lx.measureText(t+'\u2026').width>maxw)t=t.slice(0,-1);t=t.trim()+'\u2026';}
 lx.fillStyle='#f3f5f7';lx.textBaseline='middle';lx.textAlign='left';lx.fillText(t,ox,oy*0.30);
 if(F.counter){lx.font=cpx+'px '+FAM;lx.fillStyle='#7d8791';lx.textAlign='right';lx.fillText(F.counter,ox+F.gw*d,oy*0.30);lx.textAlign='left';}
 const b=F.bars,sp=[(b[1]-b[0]-1)*d,(b[2]-b[1]-1)*d,(F.gw-b[2])*d];let lpx=Math.max(8,Math.floor(oy*0.15));
 for(let i=0;i<3;i++)lpx=fit(lx,F.labels[i],lpx,sp[i]-3*d,'normal');
 const ly=oy*0.80,hb=Math.max(10,Math.floor(oy*0.22));lx.font=lpx+'px '+FAM;
 for(let i=0;i<3;i++){const x=ox+b[i]*d;lx.fillStyle='#f3f5f7';lx.fillRect(x,ly-hb/2,Math.max(2,d/2),hb);
  lx.fillText(F.labels[i],x+2*d,ly);}
 for(const p of F.leds)dot(lx,g,p[0],p[1],F.pal[p[2]]);}
function frame(){tk++;ctx.fillStyle='#000';ctx.fillRect(0,0,cv.width,cv.height);
 if(!F||F.sleep)return;const g=geom();buildBg(g);if(dirty){buildLayer(g);dirty=false;}
 ctx.drawImage(bgc,0,0);ctx.drawImage(layer,0,0);
 if(Math.floor(Date.now()/500)%2===0)for(const p of F.blink)dot(ctx,g,p[0],p[1],F.pal[p[2]]);
 for(const sc of F.scroll){const W=sc.cols.length,mx=W-sc.w+4,pos=tk%(mx+30),o=pos<15?0:Math.min(pos-15,mx);
  for(let i=0;i<sc.w;i++){const k=o+i;if(k<W)for(const r of sc.cols[k])dot(ctx,g,sc.x+i,sc.y+r,F.pal[sc.c]);}}
 const T=F.ticker,tot=T.vw+T.cols.length;tOff=(tOff+1)%tot;
 for(let i=0;i<T.vw;i++){const j=(tOff+i)%tot;if(j>=T.vw)for(const r of T.cols[j-T.vw])dot(ctx,g,T.x0+i,T.y+r,F.pal[T.c]);}}
setInterval(frame,70);
</script></body></html>"""
WEB_HTML = WEB_HTML.replace(
    "<title>", '<link rel="icon" type="image/png" href="data:image/png;base64,%s"><title>'
    % ICON_PNG_B64, 1)



class WebServer:
    def __init__(self, core, host, port):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                try:
                    if self.path.startswith("/frame"):
                        body, ctype = json.dumps(core.web_frame()).encode(), "application/json"
                    elif self.path in ("/", "/index.html"):
                        body, ctype = WEB_HTML.encode("utf-8"), "text/html; charset=utf-8"
                    else:
                        self.send_error(404)
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except Exception as e:
                    log("WWW: %s" % e)

        self.httpd = ThreadingHTTPServer((host, port), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


# ═════════════════════════ OKNO (tkinter) ═════════════════════════
class Board(tk.Tk if HAVE_TK else object):
    def __init__(self, core, kiosk=False, fullscreen=False):
        super().__init__()
        try:
            self._app_icon = tk.PhotoImage(data=ICON_PNG_B64)
            self.iconphoto(True, self._app_icon)
        except Exception:
            pass
        self.core = core
        self.kiosk = kiosk
        self.title("Tablica przystankowa")
        self.configure(bg=BG)
        self.geometry("1152x700")
        self.minsize(640, 400)
        self.d, self.gap, self.ox, self.oy = 0, 1, 0, 0
        self.bg_key, self.bg_img = None, None
        self.sig, self.frame = None, None
        self.ticker_off, self.scroll_tick, self._blink_on = 0, 0, True
        self.fullscreen = False
        self.dlg = None
        self._cfg_job = None
        self._fonts = {}
        self.families = sorted(set(tkfont.families(self)))

        self.cv = tk.Canvas(self, bg=BG, highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        if not kiosk:
            menu = tk.Menu(self)
            menu.add_command(label="Ustawienia (F2)", command=self.open_settings)
            menu.add_command(label="Pełny ekran (F11)", command=self.toggle_full)
            menu.add_command(label="Pierwsze kroki (F1)", command=self.open_welcome)
            self.config(menu=menu)
        self.bind("<F2>", self.open_settings)
        self.bind("<F11>", self.toggle_full)
        self.bind("<Escape>", lambda e: None if self.kiosk else self.set_full(False))
        self.bind("<Right>", lambda e: core.step_stop(1))
        self.bind("<Left>", lambda e: core.step_stop(-1))
        self.bind("<space>", self.toggle_pause)
        self.bind("<Key-r>", lambda e: core.wake.set())
        self.bind("<Control-q>", lambda e: self.destroy())
        for i in range(1, 10):
            self.bind("<Key-%d>" % i, lambda e, i=i: self.jump(i - 1))
        self.cv.bind("<Button-3>", self.open_settings)
        self.cv.bind("<Button-2>", self.open_settings)
        self.cv.bind("<Configure>", self.on_configure)

        self.apply_window()
        if fullscreen or core.s["fullscreen"]:
            self.after(400, lambda: self.set_full(True))
        self.after(60, self.tick)
        self.wiz = None
        self.bind("<F1>", self.open_welcome)
        if core.first_run and not kiosk and not core.cli_stops:
            self.after(1200, self.open_welcome)

    # ── okno ──
    def toggle_full(self, _=None):
        self.set_full(not self.fullscreen)

    def set_full(self, v):
        self.fullscreen = v
        self.attributes("-fullscreen", v)
        self.apply_window()

    def apply_window(self):
        s = self.core.s
        self.attributes("-topmost", bool(s["ontop"] or self.kiosk))
        hide = (self.fullscreen and s["hide_cursor"]) or self.kiosk
        self.cv.config(cursor="none" if hide else "")

    def toggle_pause(self, _=None):
        self.core.paused = not self.core.paused

    def jump(self, i):
        specs, _ = self.core.active_specs()
        if i < len(specs):
            self.core.stop_idx, self.core.rot_t = i, time.time()

    def ring(self):
        try:
            self.bell()
            if sys.platform.startswith("win"):
                import winsound
                winsound.Beep(1200, 250)
        except Exception:
            pass

    # ── układ ──
    def on_configure(self, _=None):
        if self._cfg_job:
            self.after_cancel(self._cfg_job)
        self._cfg_job = self.after(120, self.relayout)

    def relayout(self):
        core = self.core
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        if W < 50 or H < 50:
            return
        d = max(2, int(min(W * 0.94 / core.gw, H * 0.64 / core.gh)))
        self.d, self.gap = d, max(1, d // 5)
        self.ox = (W - core.gw * d) // 2
        self.oy = H - core.gh * d - int(H * 0.03)
        key = (d, core.gw, core.gh, core.s["shape"], core.c_unlit)
        if key != self.bg_key:
            self.bg_img = self.make_bg(d)
            self.bg_key = key
        self.cv.delete("bg")
        self.cv.create_image(self.ox, self.oy, anchor="nw", image=self.bg_img, tags="bg")
        self.cv.tag_lower("bg")
        self.sig = None

    def make_bg(self, d):
        core = self.core
        gap = max(1, d // 5)
        dd = d - gap
        rad = dd / 2.0
        round_ = core.s["shape"] == "round"
        rows = []
        for r in range(d):
            cell = []
            for x in range(d):
                on = x < dd and r < dd
                if on and round_:
                    on = (x + 0.5 - rad) ** 2 + (r + 0.5 - rad) ** 2 <= rad * rad + 0.3
                cell.append(core.c_unlit if on else BG)
            rows.append("{" + " ".join(cell * core.gw) + "}")
        row_img = tk.PhotoImage(width=core.gw * d, height=d)
        row_img.put(" ".join(rows), to=(0, 0))
        img = tk.PhotoImage(width=core.gw * d, height=core.gh * d)
        for gy in range(core.gh):
            img.tk.call(str(img), "copy", str(row_img), "-to", 0, gy * d)
        self._row_img = row_img
        return img

    # ── rysowanie ──
    def led(self, x, y, color, tag="s"):
        d, g = self.d, self.gap
        X, Y = self.ox + x * d, self.oy + y * d
        if self.core.s["shape"] == "round":
            self.cv.create_oval(X, Y, X + d - g, Y + d - g, fill=color, width=0, tags=tag)
        else:
            self.cv.create_rectangle(X, Y, X + d - g, Y + d - g, fill=color, width=0, tags=tag)

    def font(self, px, weight="normal"):
        pf = self.core.s["print_font"]
        fam = pf if pf in self.families else next(
            (f for f in ("Segoe UI", "SF Pro Display", "Helvetica Neue", "Noto Sans",
                         "Open Sans", "DejaVu Sans", "Arial") if f in self.families),
            "Helvetica")
        key = (fam, px, weight)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(root=self, family=fam, size=-px, weight=weight)
        return self._fonts[key]

    def fit_px(self, texts, px, maxw, weight="normal"):
        while px > 7 and any(self.font(px, weight).measure(t) > maxw for t in texts):
            px -= 1
        return px

    def tick(self):
        core, now = self.core, time.time()
        core.tick_logic(now)
        if core.pop_bell():
            self.ring()
        old = tuple(core.pal) + (core.c_unlit,)
        core.update_colors()
        if self.d and tuple(core.pal) + (core.c_unlit,) != old:
            self.relayout()
        if self.d:
            view = core.compute_view(now)
            sig = (core.view_sig(view), self.d, self.ox, self.oy, tuple(core.pal),
                   core.gw, core.gh)
            if sig != self.sig:
                self.sig = sig
                self.frame = core.compose(view)
                self.draw_static(self.frame)
            self.draw_dynamic(self.frame, now)
        self.after(70, self.tick)

    def draw_static(self, fr):
        cv, core = self.cv, self.core
        cv.delete("s")
        cv.delete("b")
        if fr.get("sleep"):
            cv.delete("t")
            cv.delete("r")
            return
        ox, oy, d, gw, pal = self.ox, self.oy, self.d, fr["gw"], core.pal
        cnt = fr["counter"]
        cnt_px = max(9, int(oy * 0.16))
        cnt_w = (self.font(cnt_px).measure(cnt) + 3 * d) if cnt else 0
        maxw = gw * d - 4 * d - cnt_w
        scale = max(50, min(120, int(core.s["header_size"]))) / 100.0
        npx = self.fit_px([fr["title"]], max(11, int(oy * 0.40 * scale)), maxw, "bold")
        hf = self.font(npx, "bold")
        title = fr["title"]
        if hf.measure(title) > maxw:
            while len(title) > 1 and hf.measure(title + "…") > maxw:
                title = title[:-1]
            title = title.rstrip() + "…"
        cv.create_text(ox, oy * 0.30, text=title, anchor="w", fill=WHITE, font=hf, tags="s")
        if cnt:
            cv.create_text(ox + gw * d, oy * 0.30, text=cnt, anchor="e", fill="#7d8791",
                           font=self.font(cnt_px), tags="s")
        b1, b2, b3 = fr["bars"]
        spans = ((b1, (b2 - b1 - 1) * d), (b2, (b3 - b2 - 1) * d), (b3, (gw - b3) * d))
        lpx = max(8, int(oy * 0.15))
        for (_bx, mw), text in zip(spans, fr["labels"]):
            lpx = self.fit_px([text], lpx, mw - 3 * d)
        ly, hb = oy * 0.80, max(10, int(oy * 0.22))
        for (bx, _mw), text in zip(spans, fr["labels"]):
            x = ox + bx * d
            cv.create_line(x, ly - hb / 2, x, ly + hb / 2, fill=WHITE, width=max(2, d // 2),
                           tags="s")
            cv.create_text(x + 2 * d, ly, text=text, anchor="w", fill=WHITE,
                           font=self.font(lpx), tags="s")
        for (x, y, c) in fr["leds"]:
            self.led(x, y, pal[c])
        for (x, y, c) in fr["blink"]:
            self.led(x, y, pal[c], "b")
        cv.itemconfigure("b", state="normal" if self._blink_on else "hidden")

    def draw_dynamic(self, fr, now):
        cv, core = self.cv, self.core
        cv.delete("t")
        cv.delete("r")
        if fr is None or fr.get("sleep"):
            return
        pal = core.pal
        cols = core.ticker(now)
        vw = core.tick_vw
        total = vw + len(cols)
        self.ticker_off = (self.ticker_off + 1) % total
        for i in range(vw):
            j = (self.ticker_off + i) % total
            if j >= vw:
                for r in cols[j - vw]:
                    self.led(2 + i, core.y_foot + r, pal[1], "t")
        self.scroll_tick += 1
        for sc in fr["scroll"]:
            cc, W, w = sc["cols"], len(sc["cols"]), sc["w"]
            mx = W - w + 4
            pos = self.scroll_tick % (mx + 30)
            o = 0 if pos < 15 else min(pos - 15, mx)
            for i in range(w):
                if o + i < W:
                    for r in cc[o + i]:
                        self.led(sc["x"] + i, sc["y"] + r, pal[sc["c"]], "r")
        phase = int(now * 2) % 2 == 0
        if phase != self._blink_on:
            self._blink_on = phase
            cv.itemconfigure("b", state="normal" if phase else "hidden")

    # ───────────────────── USTAWIENIA ─────────────────────
    def open_settings(self, _=None):
        if self.dlg is not None and self.dlg.winfo_exists():
            self.dlg.lift()
            return
        core = self.core
        s = core.s
        dlg = self.dlg = tk.Toplevel(self)
        dlg.title("Ustawienia")
        dlg.geometry("620x760")
        dlg.transient(self)
        nb = ttk.Notebook(dlg)
        nb.pack(fill="both", expand=True, padx=10, pady=(10, 4))
        chosen = list(s["stops"])
        profiles = [dict(p) for p in s["profiles"]]
        V = {}

        def var(kind, key):
            V[key] = kind(value=s[key])
            return V[key]

        def form(parent):
            parent.columnconfigure(1, weight=1)
            r = [0]

            def add(label, factory):
                if label:
                    ttk.Label(parent, text=label).grid(row=r[0], column=0, sticky="w",
                                                       pady=4, padx=(0, 10))
                    w = factory(parent)
                    w.grid(row=r[0], column=1, sticky="w", pady=4)
                else:
                    w = factory(parent)
                    w.grid(row=r[0], column=0, columnspan=2, sticky="w", pady=3)
                r[0] += 1
                return w
            return add

        def chk(add, text, key):
            add("", lambda p: ttk.Checkbutton(p, text=text, variable=var(tk.BooleanVar, key)))

        def combo(add, label, key, mapping):
            """mapping: {wartość: etykieta}; zwraca zmienną z etykietą."""
            v = tk.StringVar(value=mapping.get(s[key], list(mapping.values())[0]))
            add(label, lambda p: ttk.Combobox(p, textvariable=v, state="readonly",
                                              values=list(mapping.values()), width=30))
            return v

        # ── Przystanki ──
        t1 = ttk.Frame(nb, padding=8)
        nb.add(t1, text="Przystanki")
        ttk.Label(t1, text="Szukaj przystanku (dwuklik dodaje do tablicy):").pack(anchor="w")
        q = tk.StringVar()
        ent = ttk.Entry(t1, textvariable=q)
        ent.pack(fill="x", pady=(2, 4))
        ent.focus_set()
        f1 = ttk.Frame(t1)
        f1.pack(fill="both", expand=True)
        lb = tk.Listbox(f1, exportselection=False, height=9)
        sb = ttk.Scrollbar(f1, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        info = ttk.Label(t1, text="")
        info.pack(anchor="w")
        ttk.Button(t1, text="Dodaj do tablicy ▼", command=lambda: add_stop()).pack(
            anchor="e", pady=4)
        ttk.Label(t1, text="Na tablicy (kilka przystanków obraca się automatycznie):").pack(
            anchor="w")
        f2 = ttk.Frame(t1)
        f2.pack(fill="x")
        sel = tk.Listbox(f2, exportselection=False, height=5)
        sel.pack(side="left", fill="both", expand=True)
        bf = ttk.Frame(f2)
        bf.pack(side="right", padx=(6, 0))
        for text, cmd in (("Usuń", lambda: remove_stop()), ("▲", lambda: move(-1)),
                          ("▼", lambda: move(1)), ("Słupki…", lambda: pick_poles())):
            ttk.Button(bf, text=text, width=8, command=cmd).pack(pady=1)
        r1 = ttk.Frame(t1)
        r1.pack(fill="x", pady=6)
        ttk.Label(r1, text="Zmiana przystanku co (s):").pack(side="left")
        ttk.Spinbox(r1, from_=3, to=120, width=5, textvariable=var(tk.IntVar, "rotate")).pack(
            side="left", padx=6)
        mode = var(tk.StringVar, "mode")
        box = ttk.LabelFrame(t1, text="Pojazdy")
        box.pack(fill="x")
        for val, label in (("both", "Tramwaje i autobusy"), ("tram", "Tylko tramwaje"),
                           ("bus", "Tylko autobusy")):
            ttk.Radiobutton(box, text=label, value=val, variable=mode).pack(
                side="left", padx=8, pady=4)

        shown = []

        def populate(*_):
            text, allowed = norm(q.get()), MODE_FEEDS[mode.get()]
            kinds = {}
            for name, _sid, feed, _pole in core.stops:
                if feed in allowed:
                    kinds.setdefault(name, set()).add(FEEDS[feed])
            items = sorted((norm(n), n, ks) for n, ks in kinds.items()
                           if not text or text in norm(n))
            lb.delete(0, "end")
            shown.clear()
            for _n, name, ks in items[:3000]:
                lb.insert("end", "%s   (%s)" % (name, ", ".join(
                    KIND_PL[k] for k in ("tram", "bus") if k in ks)))
                shown.append(name)
            if shown:
                lb.selection_set(0)
            info.config(text=("Przystanków: %d" % len(shown)) if core.stops else
                        (core.progress or "Pobieranie listy przystanków…"))

        def refresh_sel():
            sel.delete(0, "end")
            for n in chosen:
                sel.insert("end", n)

        def current_pick():
            i = lb.curselection()
            return shown[i[0]] if i else None

        def add_stop(_=None):
            p = current_pick()
            if p and p not in chosen:
                chosen.append(p)
                refresh_sel()

        def remove_stop():
            i = sel.curselection()
            if i and len(chosen) > 1:
                chosen.pop(i[0])
                refresh_sel()

        def move(delta):
            i = sel.curselection()
            if i:
                a, b = i[0], i[0] + delta
                if 0 <= b < len(chosen):
                    chosen[a], chosen[b] = chosen[b], chosen[a]
                    refresh_sel()
                    sel.selection_set(b)

        def pick_poles():
            i = sel.curselection()
            if not i:
                return
            name, poles = parse_spec(chosen[i[0]])
            avail = sorted({p for (n, _s, _f, p) in core.stops if norm(n) == norm(name) and p},
                           key=lambda x: int(x))
            if not avail:
                messagebox.showinfo("Słupki", "Brak informacji o słupkach tego przystanku.",
                                    parent=dlg)
                return
            top = tk.Toplevel(dlg)
            top.title("Słupki: " + name)
            top.transient(dlg)
            top.grab_set()
            ttk.Label(top, text="Pokazuj odjazdy tylko z zaznaczonych słupków\n"
                                "(numer słupka odpowiada kierunkowi jazdy):",
                      padding=8).pack()
            vs = {p: tk.BooleanVar(value=(not poles or p in poles)) for p in avail}
            for p in avail:
                ttk.Checkbutton(top, text="słupek " + p, variable=vs[p]).pack(anchor="w", padx=16)

            def ok():
                picked = [p for p in avail if vs[p].get()]
                chosen[i[0]] = name if len(picked) in (0, len(avail)) else \
                    name + "|" + ",".join(picked)
                refresh_sel()
                top.destroy()
            ttk.Button(top, text="OK", command=ok).pack(pady=8)

        q.trace_add("write", populate)
        mode.trace_add("write", populate)
        lb.bind("<Double-Button-1>", add_stop)
        ent.bind("<Return>", add_stop)
        populate()
        refresh_sel()

        def poll():
            if dlg.winfo_exists():
                if not shown and core.stops:
                    populate()
                dlg.after(1500, poll)
        dlg.after(1500, poll)

        # ── Profile godzinowe ──
        tp = ttk.Frame(nb, padding=8)
        nb.add(tp, text="Profile")
        ttk.Label(tp, wraplength=560, text=(
            "Profil podmienia przystanki w wybranych dniach i godzinach (np. rano przystanek "
            "przy pracy, wieczorem przy domu). Pierwszy pasujący profil wygrywa; poza "
            "profilami działa lista z zakładki „Przystanki”.")).pack(anchor="w")
        pl = tk.Listbox(tp, height=10, exportselection=False)
        pl.pack(fill="both", expand=True, pady=6)

        def prof_label(p):
            dn = "".join("PWŚCPSN"[d] if d in p["days"] else "·" for d in range(7))
            span = ("%s–%s" % (p.get("from", ""), p.get("to", ""))) if (
                p.get("from") or p.get("to")) else "cały dzień"
            return "%s%s [%s %s]: %s" % ("" if p.get("enabled", True) else "(wył.) ",
                                          p.get("name", "?"), dn, span, "; ".join(p["stops"]))

        def refresh_prof():
            pl.delete(0, "end")
            for p in profiles:
                pl.insert("end", prof_label(p))

        def edit_profile(idx):
            init = dict(profiles[idx]) if idx is not None else {
                "name": "", "days": list(range(7)), "from": "06:00", "to": "10:00",
                "stops": [], "enabled": True}
            top = tk.Toplevel(dlg)
            top.title("Profil")
            top.transient(dlg)
            top.grab_set()
            fr = ttk.Frame(top, padding=10)
            fr.pack(fill="both")
            name = tk.StringVar(value=init["name"])
            t_from, t_to = tk.StringVar(value=init["from"]), tk.StringVar(value=init["to"])
            en = tk.BooleanVar(value=init.get("enabled", True))
            days = [tk.BooleanVar(value=(i in init["days"])) for i in range(7)]
            stops_var = tk.StringVar(value="; ".join(init["stops"]))
            ttk.Label(fr, text="Nazwa:").grid(row=0, column=0, sticky="w", pady=3)
            ttk.Entry(fr, textvariable=name, width=30).grid(row=0, column=1, sticky="w")
            ttk.Label(fr, text="Dni:").grid(row=1, column=0, sticky="w", pady=3)
            df = ttk.Frame(fr)
            df.grid(row=1, column=1, sticky="w")
            for i, lab in enumerate(("Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd")):
                ttk.Checkbutton(df, text=lab, variable=days[i]).pack(side="left")
            ttk.Label(fr, text="Od – do (HH:MM):").grid(row=2, column=0, sticky="w", pady=3)
            tf = ttk.Frame(fr)
            tf.grid(row=2, column=1, sticky="w")
            ttk.Entry(tf, textvariable=t_from, width=7).pack(side="left")
            ttk.Label(tf, text=" – ").pack(side="left")
            ttk.Entry(tf, textvariable=t_to, width=7).pack(side="left")
            ttk.Label(tf, text="  (puste = cały dzień)").pack(side="left")
            ttk.Label(fr, text="Przystanki (po średniku):").grid(row=3, column=0, sticky="w",
                                                                 pady=3)
            ttk.Entry(fr, textvariable=stops_var, width=46).grid(row=3, column=1, sticky="w")

            def insert_pick():
                p = current_pick()
                if p:
                    cur = [x.strip() for x in stops_var.get().split(";") if x.strip()]
                    if p not in cur:
                        stops_var.set("; ".join(cur + [p]))
            ttk.Button(fr, text="Wstaw przystanek zaznaczony na liście „Przystanki”",
                       command=insert_pick).grid(row=4, column=1, sticky="w", pady=3)
            ttk.Checkbutton(fr, text="Profil włączony", variable=en).grid(
                row=5, column=1, sticky="w")

            def ok():
                for t in (t_from.get().strip(), t_to.get().strip()):
                    if t and parse_hhmm(t) is None:
                        messagebox.showwarning("Profil", "Godzina musi mieć format HH:MM.",
                                               parent=top)
                        return
                names = [x.strip() for x in stops_var.get().split(";") if x.strip()]
                if not names:
                    messagebox.showwarning("Profil", "Podaj przynajmniej jeden przystanek.",
                                           parent=top)
                    return
                if core.stops:
                    known = {norm(n) for (n, _a, _b, _c) in core.stops}
                    bad = [x for x in names if norm(parse_spec(x)[0]) not in known]
                    if bad and not messagebox.askyesno(
                            "Profil", "Nie znaleziono: %s.\nZapisać mimo to?" % ", ".join(bad),
                            parent=top):
                        return
                new = {"name": name.get().strip() or "Profil",
                       "days": [i for i in range(7) if days[i].get()] or list(range(7)),
                       "from": t_from.get().strip(), "to": t_to.get().strip(),
                       "stops": names, "enabled": bool(en.get())}
                if idx is None:
                    profiles.append(new)
                else:
                    profiles[idx] = new
                refresh_prof()
                top.destroy()
            ttk.Button(fr, text="OK", command=ok).grid(row=6, column=1, sticky="e", pady=8)

        pb = ttk.Frame(tp)
        pb.pack(fill="x")
        ttk.Button(pb, text="Dodaj…", command=lambda: edit_profile(None)).pack(side="left")
        ttk.Button(pb, text="Edytuj…", command=lambda: pl.curselection() and edit_profile(
            pl.curselection()[0])).pack(side="left", padx=4)
        ttk.Button(pb, text="Usuń", command=lambda: pl.curselection() and (
            profiles.pop(pl.curselection()[0]), refresh_prof())).pack(side="left")
        refresh_prof()

        # ── Wygląd ──
        t2 = ttk.Frame(nb, padding=10)
        nb.add(t2, text="Wygląd")
        add = form(t2)
        faces = [("Wbudowana 5×7", "builtin"), ("Wbudowana 5×7 pogrubiona", "builtin_bold")]
        if HAVE_PIL:
            faces.insert(0, ("Automatyczna (najlepsza dostępna)", "auto"))
            faces += [(lab, "ttf:" + fn) for lab, fn in available_ttf()]
            faces.append(("Własny plik .ttf…", "file"))
        face_map = dict(faces)
        rev_face = {v: k for k, v in faces}
        cur_face = s["led_font"] if s["led_font"] in rev_face else (
            "auto" if HAVE_PIL else "builtin_bold")
        face_var = tk.StringVar(value=rev_face[cur_face])
        add("Czcionka LED:", lambda p: ttk.Combobox(
            p, textvariable=face_var, state="readonly", values=[f[0] for f in faces], width=34))
        file_var = var(tk.StringVar, "font_file")

        def pick_file():
            p = filedialog.askopenfilename(parent=dlg, title="Wybierz czcionkę",
                                           filetypes=[("Czcionki", "*.ttf *.otf *.ttc"),
                                                      ("Wszystkie", "*.*")])
            if p:
                file_var.set(p)
                face_var.set(rev_face.get("file", face_var.get()))
        add("Własny plik czcionki:", lambda p: ttk.Button(
            p, text="Wybierz plik…" if HAVE_PIL else "(wymaga: pip install pillow)",
            command=pick_file, state="normal" if HAVE_PIL else "disabled"))
        size_var = var(tk.StringVar, "text_size")

        def size_row(p):
            f = ttk.Frame(p)
            for val, label in (("S", "Mały"), ("M", "Średni"), ("L", "Duży")):
                ttk.Radiobutton(f, text=label, value=val, variable=size_var).pack(
                    side="left", padx=(0, 10))
            return f
        add("Rozmiar znaków (czcionki systemowe):", size_row)
        color_var = combo(add, "Kolor diod:", "color", COLOR_PL)
        shape_var = combo(add, "Kształt diod:", "shape", {"round": "okrągłe",
                                                         "square": "kwadratowe"})
        grid_var = combo(add, "Siatka zgaszonych diod:", "grid", GRID_PL)
        add("Jasność (%):", lambda p: ttk.Scale(
            p, from_=30, to=100, variable=var(tk.DoubleVar, "brightness"), length=200))
        chk(add, "Przyciemniaj w nocy (22:00–06:00)", "night")
        lang_var = combo(add, "Język tablicy:", "lang", {"pl": "polski", "en": "English"})
        add("Czcionka nadruku:", lambda p: ttk.Combobox(
            p, textvariable=var(tk.StringVar, "print_font"), values=[""] + self.families,
            width=30))
        add("Rozmiar nazwy przystanku (%):", lambda p: ttk.Spinbox(
            p, from_=50, to=120, increment=5, width=5,
            textvariable=var(tk.IntVar, "header_size")))
        add("Liczba odjazdów:", lambda p: ttk.Spinbox(
            p, from_=2, to=6, width=5, textvariable=var(tk.IntVar, "rows")))
        chk(add, "Animacja pojawiania się odjazdów", "animate")
        chk(add, "Miganie ostatniej minuty („<1 min”)", "blink")
        chk(add, "Przewijanie długich nazw kierunków", "scroll_long")
        chk(add, "Wskaźnik stanu danych przy zegarze (zielony / żółty / czerwony)", "indicator")

        # ── Odjazdy ──
        t3 = ttk.Frame(nb, padding=10)
        nb.add(t3, text="Odjazdy")
        add = form(t3)
        add("Odświeżanie danych co (s):", lambda p: ttk.Spinbox(
            p, from_=10, to=120, width=6, textvariable=var(tk.IntVar, "refresh")))
        add("Pokazuj odjazdy do (min):", lambda p: ttk.Spinbox(
            p, from_=15, to=360, width=6, textvariable=var(tk.IntVar, "max_ahead")))
        add("Godzina zamiast minut, gdy dalej niż (min):", lambda p: ttk.Spinbox(
            p, from_=5, to=180, width=6, textvariable=var(tk.IntVar, "clock_after")))
        add("Tylko linie (np. 2, 50, 19):", lambda p: ttk.Entry(
            p, width=28, textvariable=var(tk.StringVar, "include_lines")))
        add("Ukryj linie (np. 304, 662):", lambda p: ttk.Entry(
            p, width=28, textvariable=var(tk.StringVar, "exclude_lines")))
        chk(add, "Tylko pojazdy z danymi na żywo (bez rozkładowych)", "live_only")
        icon_var = combo(add, "Ikona wózka:", "icon_mode", {
            "data": "wg danych ZTP (jeśli dostępne)", "always": "zawsze", "never": "nigdy"})
        alert_var = combo(add, "Utrudnienia na pasku:", "alerts", {
            "relevant": "tylko dotyczące tego przystanku", "all": "wszystkie", "off": "wyłączone"})
        add("Czas dojścia na przystanek (min, 0 = wył.):", lambda p: ttk.Spinbox(
            p, from_=0, to=30, width=6, textvariable=var(tk.IntVar, "walk_min")))
        ttk.Label(t3, foreground="#666", wraplength=540, text=(
            "Przy ustawionym czasie dojścia odjazdy, na które nie zdążysz, są przygaszone, "
            "a na pasku pojawia się „Wyjdź za N min…”.")).grid(
            row=20, column=0, columnspan=2, sticky="w", pady=6)

        # ── Pasek i powiadomienia ──
        t4 = ttk.Frame(nb, padding=10)
        nb.add(t4, text="Pasek")
        add = form(t4)
        chk(add, "Jakość powietrza", "air")
        chk(add, "Pogoda w Krakowie", "weather")
        chk(add, "Data", "date")
        add("Własny komunikat:", lambda p: ttk.Entry(
            p, width=40, textvariable=var(tk.StringVar, "message")))
        add("Powiadom o liniach (np. 50, 19):", lambda p: ttk.Entry(
            p, width=28, textvariable=var(tk.StringVar, "watch_lines")))
        add("…gdy odjazd za (min):", lambda p: ttk.Spinbox(
            p, from_=1, to=15, width=6, textvariable=var(tk.IntVar, "watch_min")))
        chk(add, "Dźwięk powiadomienia", "sound")

        # ── Okno, sieć, dane ──
        t5 = ttk.Frame(nb, padding=10)
        nb.add(t5, text="Okno i sieć")
        add = form(t5)
        chk(add, "Start w trybie pełnoekranowym", "fullscreen")
        chk(add, "Okno zawsze na wierzchu", "ontop")
        chk(add, "Ukryj kursor w trybie pełnoekranowym", "hide_cursor")
        add("Wygaszanie tablicy od (HH:MM):", lambda p: ttk.Entry(
            p, width=8, textvariable=var(tk.StringVar, "sleep_from")))
        add("…do (HH:MM):", lambda p: ttk.Entry(
            p, width=8, textvariable=var(tk.StringVar, "sleep_to")))
        chk(add, "Udostępnij tablicę jako stronę WWW (przeglądarka, telewizor, tablet)", "web")
        add("Port strony WWW:", lambda p: ttk.Spinbox(
            p, from_=1024, to=65535, width=8, textvariable=var(tk.IntVar, "web_port")))
        chk(add, "Dostępna w sieci lokalnej (inaczej tylko ten komputer)", "web_lan")
        url_lbl = ttk.Label(t5, foreground="#666", wraplength=540,
                            text=("Adres: http://localhost:%s/  (podwójne kliknięcie w "
                                  "przeglądarce = pełny ekran)" % s["web_port"]) +
                            (("\nBłąd serwera: " + core.web_error) if core.web_error else ""))
        url_lbl.grid(row=30, column=0, columnspan=2, sticky="w", pady=6)

        def export_settings():
            p = filedialog.asksaveasfilename(parent=dlg, defaultextension=".json",
                                             initialfile="tablica-ustawienia.json")
            if p:
                Path(p).write_text(json.dumps(core.s, ensure_ascii=False, indent=2),
                                   encoding="utf-8")

        def import_settings():
            p = filedialog.askopenfilename(parent=dlg, filetypes=[("JSON", "*.json")])
            if not p:
                return
            try:
                data = json.loads(Path(p).read_text(encoding="utf-8"))
                core.s.update({k: v for k, v in data.items() if k in DEFAULTS})
            except Exception as e:
                messagebox.showerror("Import", "Nie udało się wczytać pliku: %s" % e,
                                     parent=dlg)
                return
            core.apply_settings()
            self.after_apply()
            dlg.destroy()

        def open_folder():
            try:
                import webbrowser
                webbrowser.open(DATA_DIR.as_uri())
            except Exception:
                messagebox.showinfo("Folder danych", str(DATA_DIR), parent=dlg)

        bar = ttk.Frame(t5)
        bar.grid(row=31, column=0, columnspan=2, sticky="w", pady=8)
        ttk.Button(bar, text="Eksportuj ustawienia…", command=export_settings).pack(side="left")
        ttk.Button(bar, text="Importuj…", command=import_settings).pack(side="left", padx=4)
        ttk.Button(bar, text="Folder danych i log", command=open_folder).pack(side="left")
        ttk.Label(t5, foreground="#666", wraplength=540, text=(
            "Skróty: F1 – pierwsze kroki, F2 – ustawienia, F11 – pełny ekran, ←/→ – przystanek, Spacja – pauza "
            "rotacji, R – odśwież, 1–9 – przystanek nr…, Ctrl+Q – wyjście.")).grid(
            row=32, column=0, columnspan=2, sticky="w")
        ttk.Label(t5, foreground="#666", wraplength=540, text=(
            "%s %s  ·  autor: %s\nDane: ZTP Kraków (otwarte dane GTFS), Open-Meteo.")
            % (APP_NAME, APP_VERSION, APP_AUTHOR)).grid(
            row=33, column=0, columnspan=2, sticky="w", pady=(10, 0))

        # ── zapis ──
        def collect():
            for key, v in V.items():
                try:
                    s[key] = v.get()
                except tk.TclError:
                    pass
            s["stops"] = list(chosen)
            s["profiles"] = [dict(p) for p in profiles]
            s["led_font"] = face_map.get(face_var.get(), "auto")
            s["color"] = {v: k for k, v in COLOR_PL.items()}.get(color_var.get(), "amber")
            s["shape"] = "round" if shape_var.get().startswith("okr") else "square"
            s["grid"] = {v: k for k, v in GRID_PL.items()}.get(grid_var.get(), "faint")
            s["lang"] = "en" if lang_var.get() == "English" else "pl"
            s["icon_mode"] = {"zawsze": "always", "nigdy": "never"}.get(
                icon_var.get(), "data")
            s["alerts"] = ("all" if alert_var.get() == "wszystkie" else
                           "off" if alert_var.get() == "wyłączone" else "relevant")
            clamp = {"brightness": (30, 100), "rows": (2, 6), "refresh": (10, 120),
                     "rotate": (3, 120), "max_ahead": (15, 360), "clock_after": (5, 180),
                     "header_size": (50, 120), "walk_min": (0, 30), "watch_min": (1, 15),
                     "web_port": (1024, 65535)}
            for k, (lo, hi) in clamp.items():
                s[k] = max(lo, min(hi, int(float(s[k]))))
            core.apply_settings()
            self.after_apply()

        def save():
            collect()
            dlg.destroy()

        def refetch():
            for p in DATA_DIR.glob("*"):
                if p.name not in (SETTINGS_FILE.name, "log.txt", "log.old.txt"):
                    try:
                        p.unlink()
                    except Exception:
                        pass
            core.stops, core.sched, core.st = [], {}, {}
            core.stops_retry = 0
            core.wake.set()
            populate()

        btns = ttk.Frame(dlg)
        btns.pack(fill="x", padx=10, pady=10)
        ttk.Button(btns, text="Pobierz rozkłady ponownie", command=refetch).pack(side="left")
        ttk.Button(btns, text="Anuluj", command=dlg.destroy).pack(side="right")
        ttk.Button(btns, text="Zapisz", command=save).pack(side="right", padx=6)
        ttk.Button(btns, text="Zastosuj", command=collect).pack(side="right")

    # ── kreator pierwszego uruchomienia i samouczek (F1) ──
    def open_welcome(self, _=None):
        try:
            self._open_welcome()
        except Exception as e:
            log("Kreator startowy: %s" % e)

    def _open_welcome(self):
        old = getattr(self, "wiz", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return
        core = self.core
        s = core.s
        wiz = self.wiz = tk.Toplevel(self)
        wiz.title("Tablica przystankowa – pierwsze kroki")
        wiz.geometry("600x590")
        wiz.minsize(560, 540)
        wiz.transient(self)
        try:
            wiz.iconphoto(False, self._app_icon)
        except Exception:
            pass
        f_big = tkfont.nametofont("TkDefaultFont").copy()
        f_big.configure(size=15, weight="bold")
        f_mid = tkfont.nametofont("TkDefaultFont").copy()
        f_mid.configure(size=11, weight="bold")
        self._wiz_fonts = (f_big, f_mid)

        mode_var = tk.StringVar(value=s["mode"])
        color_var = tk.StringVar(value=s["color"])
        full_var = tk.BooleanVar(value=bool(s["fullscreen"]))
        air_var = tk.BooleanVar(value=bool(s["air"]))
        wx_var = tk.BooleanVar(value=bool(s["weather"]))
        q = tk.StringVar()
        pick = {"name": None}
        state = {"i": 0, "job": None}

        head = ttk.Frame(wiz, padding=(18, 14, 18, 6))
        head.pack(fill="x")
        try:
            self._wiz_img = self._app_icon.subsample(2, 2)
            ttk.Label(head, image=self._wiz_img).pack(side="left", padx=(0, 12))
        except Exception:
            pass
        title_lbl = ttk.Label(head, font=f_big)
        title_lbl.pack(side="left")
        step_lbl = ttk.Label(head, foreground="#777")
        step_lbl.pack(side="right")
        ttk.Separator(wiz).pack(fill="x")
        foot = ttk.Frame(wiz, padding=12)
        foot.pack(side="bottom", fill="x")
        body = ttk.Frame(wiz, padding=(18, 10))
        body.pack(fill="both", expand=True)
        btn_skip = ttk.Button(foot, text="Pomiń")
        btn_next = ttk.Button(foot)
        btn_back = ttk.Button(foot, text="◀ Wstecz")
        btn_skip.pack(side="left")
        btn_next.pack(side="right")
        btn_back.pack(side="right", padx=6)

        def para(text, **kw):
            ttk.Label(body, text=text, wraplength=530, justify="left", **kw).pack(
                anchor="w", pady=(0, 8))

        def page_welcome():
            para("Ten krótki kreator pokaże Ci, jak działa tablica, i ustawi to, co "
                 "najważniejsze. Zajmie około minuty.")
            para("Tablica pokazuje na żywo najbliższe odjazdy tramwajów i autobusów "
                 "z wybranego przystanku w Krakowie – jak tablica LED na prawdziwym "
                 "przystanku. Okno za tym kreatorem to już działająca tablica.")
            para("Wszystko, co wybierzesz, możesz później zmienić w ustawieniach (F2). "
                 "Ten kreator otworzysz ponownie klawiszem F1.")
            ttk.Label(body, text="Autor: %s" % APP_AUTHOR, foreground="#777").pack(
                anchor="w", pady=(16, 0))

        def page_mode():
            para("Jakimi pojazdami jeździsz?")
            for val, label in (("both", "Tramwaje i autobusy"), ("tram", "Tylko tramwaje"),
                               ("bus", "Tylko autobusy")):
                ttk.Radiobutton(body, text=label, value=val, variable=mode_var).pack(
                    anchor="w", pady=3)

        def page_stop():
            para("Wpisz nazwę przystanku i wybierz go z listy. Kilka przystanków "
                 "(z automatyczną rotacją) dodasz później w ustawieniach.")
            ent = ttk.Entry(body, textvariable=q)
            ent.pack(fill="x")
            ent.focus_set()
            fr = ttk.Frame(body)
            fr.pack(fill="both", expand=True, pady=6)
            lb = tk.Listbox(fr, exportselection=False, height=10)
            sb = ttk.Scrollbar(fr, orient="vertical", command=lb.yview)
            lb.configure(yscrollcommand=sb.set)
            lb.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            info = ttk.Label(body, foreground="#777")
            info.pack(anchor="w")
            shown = []

            def on_pick(_=None):
                i = lb.curselection()
                if i:
                    pick["name"] = shown[i[0]]

            def populate(*_):
                text, allowed = norm(q.get()), MODE_FEEDS[mode_var.get()]
                kinds = {}
                for name, _sid, feed, _pole in core.stops:
                    if feed in allowed:
                        kinds.setdefault(name, set()).add(FEEDS[feed])
                items = sorted((norm(n), n, ks) for n, ks in kinds.items()
                               if not text or text in norm(n))
                lb.delete(0, "end")
                shown.clear()
                for _n, name, ks in items[:3000]:
                    lb.insert("end", "%s   (%s)" % (name, ", ".join(
                        KIND_PL[k] for k in ("tram", "bus") if k in ks)))
                    shown.append(name)
                want = pick["name"] or (s["stops"][0] if s["stops"] else None)
                if want in shown:
                    i = shown.index(want)
                    lb.selection_set(i)
                    lb.see(i)
                elif shown and text:
                    lb.selection_set(0)
                    on_pick()
                info.config(text="Przystanków: %d" % len(shown))

            def poll():
                try:
                    if not lb.winfo_exists():
                        return
                except Exception:
                    return
                if core.stops:
                    populate()
                else:
                    info.config(text=(core.progress or "Pobieranie listy przystanków…") +
                                "  (możesz kliknąć Dalej i wybrać przystanek później)")
                    state["job"] = wiz.after(700, poll)

            lb.bind("<<ListboxSelect>>", on_pick)
            lb.bind("<Double-Button-1>", lambda e: (on_pick(), go_next()))
            ent.bind("<KeyRelease>", populate)
            poll()

        def page_look():
            para("Wybierz kolor diod.")
            grid = ttk.Frame(body)
            grid.pack(anchor="w")
            for n, key in enumerate(COLORS):
                cell = ttk.Frame(grid)
                cell.grid(row=n // 2, column=n % 2, sticky="w", padx=(0, 28), pady=3)
                tk.Label(cell, bg=COLORS[key][0], width=3).pack(side="left")
                ttk.Radiobutton(cell, text=COLOR_PL[key].capitalize(), value=key,
                                variable=color_var).pack(side="left", padx=8)
            ttk.Separator(body).pack(fill="x", pady=12)
            ttk.Checkbutton(body, text="Uruchamiaj na pełnym ekranie (F11 przełącza)",
                            variable=full_var).pack(anchor="w", pady=2)
            ttk.Checkbutton(body, text="Pokazuj jakość powietrza w Krakowie",
                            variable=air_var).pack(anchor="w", pady=2)
            ttk.Checkbutton(body, text="Pokazuj pogodę", variable=wx_var).pack(
                anchor="w", pady=2)

        def page_how():
            para("Tablica pokazuje najbliższe odjazdy: linię, kierunek i godzinę odjazdu. "
                 "Dane na żywo pochodzą z ZTP Kraków; gdy ich brakuje, program pokazuje "
                 "godziny z rozkładu.")
            ttk.Label(body, text="Przydatne klawisze", font=f_mid).pack(anchor="w", pady=(4, 4))
            keys = (("F2 / prawy przycisk myszy", "ustawienia"), ("F11", "pełny ekran"),
                    ("←  /  →", "zmiana przystanku"), ("Spacja", "wstrzymaj / wznów rotację"),
                    ("R", "odśwież dane"), ("1–9", "przystanek numer…"),
                    ("F1", "ten kreator"), ("Ctrl+Q", "wyjście"))
            tbl = ttk.Frame(body)
            tbl.pack(anchor="w")
            for r, (k, d) in enumerate(keys):
                ttk.Label(tbl, text=k, font=f_mid).grid(row=r, column=0, sticky="w",
                                                        padx=(0, 18), pady=1)
                ttk.Label(tbl, text=d).grid(row=r, column=1, sticky="w")
            ttk.Label(body, wraplength=530, justify="left", text=(
                "W ustawieniach (F2) znajdziesz m.in.: kilka przystanków z rotacją, filtry "
                "linii, powiadomienie o wybranej linii, wygląd diod oraz udostępnienie "
                "tablicy jako strony WWW.")).pack(anchor="w", pady=(12, 0))

        pages = [("Witaj w Tablicy przystankowej", page_welcome), ("Pojazdy", page_mode),
                 ("Twój przystanek", page_stop), ("Wygląd i start", page_look),
                 ("Jak to działa", page_how)]

        def show(i):
            if state["job"]:
                try:
                    wiz.after_cancel(state["job"])
                except Exception:
                    pass
                state["job"] = None
            state["i"] = i
            for w in body.winfo_children():
                w.destroy()
            title, builder = pages[i]
            title_lbl.config(text=title)
            step_lbl.config(text="Krok %d z %d" % (i + 1, len(pages)))
            builder()
            btn_back.config(state="normal" if i else "disabled")
            btn_next.config(text="Zakończ" if i == len(pages) - 1 else
                            ("Zaczynamy ▶" if i == 0 else "Dalej ▶"))

        def close():
            if state["job"]:
                try:
                    wiz.after_cancel(state["job"])
                except Exception:
                    pass
            wiz.destroy()

        def skip():
            if core.first_run:
                core.first_run = False
                core.apply_settings()       # zapis ustawień domyślnych – kreator nie wróci
            close()

        def finish():
            s["mode"] = mode_var.get()
            if pick["name"]:
                s["stops"] = [pick["name"]]
            s["color"] = color_var.get()
            s["fullscreen"] = bool(full_var.get())
            s["air"] = bool(air_var.get())
            s["weather"] = bool(wx_var.get())
            core.first_run = False
            close()
            core.apply_settings()
            self.after_apply()
            if s["fullscreen"] != self.fullscreen:
                self.set_full(s["fullscreen"])

        def go_next(_=None):
            if state["i"] >= len(pages) - 1:
                finish()
            else:
                show(state["i"] + 1)

        def go_back(_=None):
            if state["i"] > 0:
                show(state["i"] - 1)

        btn_next.config(command=go_next)
        btn_back.config(command=go_back)
        btn_skip.config(command=skip)
        wiz.protocol("WM_DELETE_WINDOW", skip)
        show(0)

    def after_apply(self):
        self._fonts.clear()
        self.bg_key = None
        self.apply_window()
        self.relayout()


# ═════════════════════════ START ═════════════════════════
def main():
    ap = argparse.ArgumentParser(description="Tablica przystankowa ZTP Kraków")
    ap.add_argument("name", nargs="*", help="nazwa przystanku (na tę sesję)")
    ap.add_argument("--stop", action="append", default=[], help="przystanek (można powtarzać)")
    ap.add_argument("--kiosk", action="store_true", help="pełny ekran, bez menu i kursora")
    ap.add_argument("--fullscreen", action="store_true")
    ap.add_argument("--headless", action="store_true", help="bez okna – tylko strona WWW")
    ap.add_argument("--web", nargs="?", const=8765, type=int, metavar="PORT",
                    help="włącz stronę WWW (domyślnie port 8765)")
    ap.add_argument("--lan", action="store_true", help="strona WWW dostępna w sieci lokalnej")
    ap.add_argument("--no-air", action="store_true", help="wyłącz jakość powietrza")
    ap.add_argument("--version", action="version",
                    version="%s %s – autor: %s" % (APP_NAME, APP_VERSION, APP_AUTHOR))
    a = ap.parse_args()

    stops = list(a.stop)
    if a.name:
        stops.insert(0, " ".join(a.name))
    core = Core(stops or None)
    if a.web:
        core.s["web"], core.s["web_port"] = True, a.web
    if a.lan:
        core.s["web_lan"] = True
    if a.headless:
        core.s["web"] = True
    if a.no_air:
        core.s["air"] = False
    core.start()

    if a.headless:
        print("Tablica działa bez okna: http://%s:%s/  (Ctrl+C kończy)" % (
            "0.0.0.0" if core.s["web_lan"] else "localhost", core.s["web_port"]))
        try:
            while True:
                core.tick_logic(time.time())
                core.update_colors()
                time.sleep(0.25)
        except KeyboardInterrupt:
            return
    if not HAVE_TK:
        sys.exit("Brak biblioteki tkinter – użyj trybu --headless albo zainstaluj python3-tk.")
    Board(core, kiosk=a.kiosk, fullscreen=a.fullscreen or a.kiosk).mainloop()


if __name__ == "__main__":
    main()
