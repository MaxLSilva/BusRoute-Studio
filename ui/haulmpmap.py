"""Mapa do HaulMP desenhado como no site (map.haulmp.com).

Os dados sao os mesmos do site: tiles vectoriais em /tiles/{z}/{x}/{y}.pbf,
fronteiras e agua em GeoJSON, e a paleta do proprio estilo MapLibre. O site
renderiza com WebGL; aqui o mesmo estilo e desenhado num Canvas do Tk com a
mesma projecao (Web Mercator), as mesmas cores e as mesmas larguras de linha
por zoom. Rede e protobuf correm sempre fora do fio do Tk.
"""
from __future__ import annotations

import json
import math
import os
import queue
import threading
import tkinter as tk
import urllib.request

BASE = "https://map.haulmp.com"
TILE_Q = "?v=1622-iceland-20261110"     # o mesmo sufixo que o site pede
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36 BusRouteStudio/1.0")
GEO_DIR = os.path.join(os.path.expanduser("~"), "AppData", "Local", "BusRouteETS2", "geo")
MIN_Z, MAX_Z = 3.0, 14.0
BOX = (-25.6209, 34.9619, 33.2913, 71.5585)     # limites do site

# ------------------------------------------------------------------ paleta
BG = "#272c2e"
WATER = "#18252c"
BORDER = "#5b6669"
ROAD_CASE = "#161b1d"
CITY_TEXT = "#e2e2d9"
HALO = "#24282b"
COUNTRY_TEXT = "#89999b"
FERRY = "#71aabc"
PLAYER = "#63b2f2"
PLAYER_ME = "#a8dcff"
WARN = "#d0ac72"
FREE = "#dfc071"
DIVIDED = "#c1ab73"
OTHER = "#ae9e75"
FILLS = ("#b5a26f", "#454849", "#35393a", "#354a3e", "#80392c",
         "#508151", "#344a66", "#b8a252", "#66527d")

# orcamentos: o Tk paga por item e por ponto em cada repintura
MAX_ROAD_POINTS = 26000
MAX_FILL_ITEMS = 260
MAX_WATER_ITEMS = 90
MAX_LABELS = 26


# --------------------------------------------------------------- geometria
def _lat2y(lat):
    lat = max(-85.0, min(85.0, lat))
    s = math.sin(math.radians(lat))
    return math.log((1.0 + s) / (1.0 - s)) / 2.0


def _y2lat(y):
    return math.degrees(2.0 * math.atan(math.exp(y)) - math.pi / 2.0)


def _interp(pairs, z):
    if z <= pairs[0][0]:
        return pairs[0][1]
    for (z0, v0), (z1, v1) in zip(pairs, pairs[1:]):
        if z <= z1:
            return v0 + (v1 - v0) * (z - z0) / float(z1 - z0)
    return pairs[-1][1]


def _interp_exp(pairs, z, base):
    if z <= pairs[0][0]:
        return pairs[0][1]
    for (z0, v0), (z1, v1) in zip(pairs, pairs[1:]):
        if z <= z1:
            t = (z - z0) / float(z1 - z0)
            if v0 == v1:
                return v0
            p = base ** t
            return v0 + (v1 - v0) * (p - 1.0) / (base - 1.0)
    return pairs[-1][1]


def _road_width(z):
    # ["interpolate", ["exponential", 1.5], ["zoom"], 3, 0.7, 14, 28]
    return _interp_exp(((3, 0.7), (14, 28.0)), z, 1.5)


def _casing_width(z):
    return _interp_exp(((3, 1.4), (14, 32.0)), z, 1.5)


def _city_size(z):
    # ["interpolate", ["linear"], ["zoom"], 4, 11, 8, 15, 13, 19]
    return _interp(((4, 11.0), (8, 15.0), (13, 19.0)), z)


def _road_color(road_type):
    if road_type == "freeway":
        return FREE
    if road_type == "divided":
        return DIVIDED
    return OTHER


def _fill_color(index):
    if isinstance(index, int) and 0 <= index < len(FILLS):
        return FILLS[index]
    return FILLS[1]


def _ring_box(ring):
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    if not xs:
        return 0.0, 0.0, 0.0, 0.0, 0.0
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    return (x1 - x0) * (y1 - y0), x0, y0, x1, y1


def _thin(ring, cap):
    n = len(ring)
    if n <= cap or cap < 3:
        return ring
    step = n / float(cap)
    return [ring[int(i * step)] for i in range(cap)]


def _flat(cuts):
    """Junta trocos num so caminho, repetindo o ultimo ponto entre eles."""
    out = []
    for cut in cuts:
        if len(cut) < 4:
            continue
        if out:
            out.extend(out[-2:])
        out.extend(cut)
    return out

