"""Tokens visuais do BusRoute Studio, com temas trocaveis a quente.

O modulo guarda a paleta viva em variaveis de modulo: todos os ecras leem
``T.PANEL``, ``T.TXT`` no momento em que constroem os widgets. Trocar de tema
consiste em reescrever estas variaveis e reconstruir a janela (ver
``AppWindow.aplicar_tema``), por isso nenhum widget antigo fica com cores
presas.
"""
from __future__ import annotations

import tkinter.font as tkfont


# ---- paletas -----------------------------------------------------------
# Cada tema define os mesmos nomes. "amber" e o acento (botoes, destaques) e
# "amber2" e a variante de hover/realce. Em temas claros o acento e escuro
# o bastante para levar texto branco (ON_ACCENT).

THEMES = {
    "midnight": {
        "label": "Meia-noite",
        "hint": "Azul profundo com acento ambar - o tema original",
        "dark": True,
        "palette": {
            "BG": "#05080c", "SIDEBAR": "#080c13", "PANEL": "#0b1017",
            "PANEL2": "#0f1620", "RAISE": "#141d28", "LINE": "#141d29",
            "LINE2": "#1f2c3c", "MAPBG": "#070b11",
            "TXT": "#ffffff", "MUTED": "#c3cedd", "DIM": "#9aa9bd",
            "AMBER": "#f5a524", "AMBER2": "#ffc46b", "ON_ACCENT": "#12151b",
            "ORANGE": "#ff7a3d", "CYAN": "#38bdf8", "GREEN": "#34d399",
            "VIOLET": "#a78bfa", "RED": "#f87171",
        },
    },
    "grafite": {
        "label": "Grafite",
        "hint": "Cinza neutro com acento azul - sobrio e de baixo brilho",
        "dark": True,
        "palette": {
            "BG": "#0a0c10", "SIDEBAR": "#0e1116", "PANEL": "#131820",
            "PANEL2": "#181e27", "RAISE": "#212934", "LINE": "#1c222b",
            "LINE2": "#2b3441", "MAPBG": "#0b0f14",
            "TXT": "#f6f8fb", "MUTED": "#b8c1cf", "DIM": "#8b96a6",
            "AMBER": "#4f8cff", "AMBER2": "#8ab6ff", "ON_ACCENT": "#07101f",
            "ORANGE": "#fb923c", "CYAN": "#22d3ee", "GREEN": "#34d399",
            "VIOLET": "#a78bfa", "RED": "#f87171",
        },
    },
    "aurora": {
        "label": "Aurora",
        "hint": "Claro e limpo, acento indigo - para trabalhar de dia",
        "dark": False,
        "palette": {
            "BG": "#eef1f7", "SIDEBAR": "#e7ebf3", "PANEL": "#ffffff",
            "PANEL2": "#f4f7fc", "RAISE": "#e9edf6", "LINE": "#dde3ee",
            "LINE2": "#c6d0e2", "MAPBG": "#dfe6f2",
            "TXT": "#0d1420", "MUTED": "#3f4a5c", "DIM": "#69768a",
            "AMBER": "#4f46e5", "AMBER2": "#3f37c9", "ON_ACCENT": "#ffffff",
            "ORANGE": "#c2410c", "CYAN": "#0e7490", "GREEN": "#047857",
            "VIOLET": "#6d28d9", "RED": "#b91c1c",
        },
    },
    "areia": {
        "label": "Areia",
        "hint": "Claro e quente, acento terracota - descansado para a vista",
        "dark": False,
        "palette": {
            "BG": "#f5f1ea", "SIDEBAR": "#efe9dd", "PANEL": "#fffdf9",
            "PANEL2": "#f9f5ed", "RAISE": "#efe7d9", "LINE": "#e5dccb",
            "LINE2": "#d3c5ac", "MAPBG": "#e8dfcf",
            "TXT": "#1b1712", "MUTED": "#4b4238", "DIM": "#7b7063",
            "AMBER": "#c2410c", "AMBER2": "#9a3412", "ON_ACCENT": "#ffffff",
            "ORANGE": "#ea580c", "CYAN": "#0f766e", "GREEN": "#15803d",
            "VIOLET": "#7c3aed", "RED": "#b91c1c",
        },
    },
}

ORDER = ("midnight", "grafite", "aurora", "areia")
CURRENT = "midnight"
DARK = True

# preenchidos por set_theme(); existem aqui para os imports e ferramentas
BG = SIDEBAR = PANEL = PANEL2 = RAISE = LINE = LINE2 = MAPBG = ""
TXT = MUTED = DIM = AMBER = AMBER2 = ON_ACCENT = ""
ORANGE = CYAN = GREEN = VIOLET = RED = ""

FAMILY = "Segoe UI"
MONO = "Cascadia Mono"


def set_theme(name):
    """Troca a paleta viva. Devolve o nome efetivamente aplicado."""
    global CURRENT, DARK
    name = name if name in THEMES else "midnight"
    pal = THEMES[name]["palette"]
    globals().update(pal)
    CURRENT = name
    DARK = bool(THEMES[name]["dark"])
    return name


def is_dark():
    return DARK


def theme_label(name=None):
    return THEMES[name or CURRENT]["label"]


def swatch(name):
    """Tres cores para a miniatura do tema na lista."""
    p = THEMES[name]["palette"]
    return (p["BG"], p["PANEL"], p["AMBER"])


def _pick_mono():
    try:
        fams = set(tkfont.families())
    except Exception:
        return "Consolas"
    for name in ("Cascadia Mono", "Cascadia Code", "Consolas", "Courier New"):
        if name in fams:
            return name
    return "Consolas"


def init(root, theme=None):
    global MONO
    if theme:
        set_theme(theme)
    MONO = _pick_mono()
    _fontes.clear()          # os objetos Font ficam presos a raiz antiga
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


_fontes = {}


def _fonte(spec):
    """Objeto Font em cache por especificação.

    tkfont.Font(font=spec) paga uma ida e volta ao Tcl em cada chamada; as
    construções de vista chamam measure centenas de vezes, e era aí que ia
    uma boa parte dos ~1 s por aba. O cache vale para toda a aplicação e é
    limpo no init (a raiz nova não partilha interpretadores com a antiga).
    """
    f = _fontes.get(spec)
    if f is None:
        f = tkfont.Font(font=spec)
        _fontes[spec] = f
    return f


def measure(spec, text):
    try:
        return _fonte(spec).measure(text)
    except tk.TclError:
        _fontes.pop(spec, None)
        try:
            return _fonte(spec).measure(text)
        except Exception:
            return 0


def linespace(spec):
    try:
        return _fonte(spec).metrics("linespace")
    except tk.TclError:
        _fontes.pop(spec, None)
        try:
            return _fonte(spec).metrics("linespace")
        except Exception:
            return 12


def mix(c1, c2, t):
    """Mistura duas cores hex (#rrggbb).

    Nos temas claros, misturar com branco serve para "levantar" uma cor e
    passa a misturar com preto: sem isto, os hovers e as superficies suaves
    de todos os widgets desapareciam contra o fundo branco.
    """
    if not DARK and str(c2).lower() == "#ffffff":
        c2 = "#000000"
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


set_theme(CURRENT)