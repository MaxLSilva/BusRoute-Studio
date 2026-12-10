"""Tokens visuais do BusRoute Studio (tema escuro)."""
from __future__ import annotations

import tkinter.font as tkfont

# ---- cores -------------------------------------------------------------
BG = "#05080c"
SIDEBAR = "#080c13"
PANEL = "#0b1017"
PANEL2 = "#0f1620"
RAISE = "#141d28"
LINE = "#141d29"
LINE2 = "#1f2c3c"

# Texto branco de verdade no corpo, cinza claro nas notas e cinza medio nas
# micro-etiquetas: o contraste minimo nos paineis passa os 7:1.
TXT = "#ffffff"
MUTED = "#c3cedd"
DIM = "#9aa9bd"

AMBER = "#f5a524"
AMBER2 = "#ffc46b"
ORANGE = "#ff7a3d"
CYAN = "#38bdf8"
GREEN = "#34d399"
VIOLET = "#a78bfa"
RED = "#f87171"

FAMILY = "Segoe UI"
MONO = "Cascadia Mono"


def _pick_mono():
    try:
        fams = set(tkfont.families())
    except Exception:
        return "Consolas"
    for name in ("Cascadia Mono", "Cascadia Code", "Consolas", "Courier New"):
        if name in fams:
            return name
    return "Consolas"


def init(root):
    global MONO
    MONO = _pick_mono()
    try:
        root.option_add("*Font", font(9))
    except Exception:
        pass


_cache = {}


def font(size, weight="normal", family=None, slant="roman"):
    size = int(round(size))
    key = (size, weight, family or FAMILY, slant)
    if key not in _cache:
        _cache[key] = (family or FAMILY, size, weight, slant)
    return _cache[key]


def mono_font(size, weight="normal"):
    return font(size, weight, MONO)


def measure(spec, text):
    return tkfont.Font(font=spec).measure(text)


def linespace(spec):
    return tkfont.Font(font=spec).metrics("linespace")


def mix(c1, c2, t):
    """Mistura duas cores hex (#rrggbb)."""
    c1 = c1.lstrip("#")
    c2 = c2.lstrip("#")
    r1, g1, b1 = int(c1[0:2], 16), int(c1[2:4], 16), int(c1[4:6], 16)
    r2, g2, b2 = int(c2[0:2], 16), int(c2[2:4], 16), int(c2[4:6], 16)
    r = round(r1 + (r2 - r1) * t)
    g = round(g1 + (g2 - g1) * t)
    b = round(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


def lighten(c, t=0.12):
    return mix(c, "#ffffff", t)


def darken(c, t=0.12):
    return mix(c, "#000000", t)


def round_rect(canvas, x1, y1, x2, y2, r, **kw):
    """Desenha um retangulo arredondado suave num Canvas."""
    pts = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, **kw)
