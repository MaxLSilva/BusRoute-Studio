"""Cliente do mapa ao vivo do HaulMP (map.haulmp.com).

O HaulMP publica o estado do multiplayer em /api/live e a lista de servidores
em /api/servers. As posicoes vem em coordenadas do mundo do ETS2 (metros);
a conversao para latitude/longitude usa a mesma projecao que o site usa
(Lambert Conformal Conic, R=6370997, lat_1=37, lat_2=65, lat_0=50, lon_0=15),
por isso os pontos caem exatamente onde caem no mapa oficial.
"""
from __future__ import annotations

import json
import math
import threading
import time
import urllib.error
import urllib.request

BASE = "https://map.haulmp.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/126.0.0.0 Safari/537.36 BusRouteStudio/1.0")

SERVERS = (("europe1", "Europe 1"), ("traffic", "Traffic 1"), ("events", "Events"))
SERVER_NAMES = dict(SERVERS)

# ------------------------------------------------------------------ projecao
_R = 6370997.0
_D = math.pi / 180.0
_LAT1, _LAT2, _LAT0, _LON0 = 37.0, 65.0, 50.0, 15.0
_P1, _P2, _P0 = _LAT1 * _D, _LAT2 * _D, _LAT0 * _D
_N = (math.log(math.cos(_P1) / math.cos(_P2)) /
      math.log(math.tan(math.pi / 4 + _P2 / 2) / math.tan(math.pi / 4 + _P1 / 2)))
_F = math.cos(_P1) * math.tan(math.pi / 4 + _P1 / 2) ** _N / _N
_RHO0 = _R * _F / math.tan(math.pi / 4 + _P0 / 2) ** _N


def _lcc_inverse(x, y):
    rho0 = _RHO0 if _N > 0 else -_RHO0
    rho = math.hypot(x, rho0 - y)
    if _N < 0:
        rho = -rho
    theta = math.atan2(x, rho0 - y)
    lon = (_LON0 * _D + theta / _N) / _D
    lat = (2 * math.atan((_R * _F / rho) ** (1 / _N)) - math.pi / 2) / _D
    return lon, lat


def to_lonlat(x, z):
    """Converte coordenadas do mundo do ETS2 (metros) em (lon, lat)."""
    a, s = x - 16660.0, z - 4150.0
    ix, iz = math.floor(x / 4000.0), math.floor(z / 4000.0)
    if ix <= -8 and -20 < iz <= -2 and not (ix == -8 and iz == -2):
        a = (a - 15550.0) * 0.75
        s = (s - 2750.0) * 0.75
    return _lcc_inverse(a * 0.0001729241463 * _R * _D, s * -0.000171570875 * _R * _D)


# ------------------------------------------------------------------- pedidos
def _get(path, timeout=6.0):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_servers():
    data = _get("/api/servers", timeout=5.0)
    out = []
    if isinstance(data, list):
        for s in data:
            out.append({"id": s.get("id"), "name": s.get("name") or s.get("id"),
                        "online": bool(s.get("online")), "players": int(s.get("players") or 0)})
    return out


def _event_kind(name, kind):
    k = (kind or "").lower()
    if "accident" in k or "accident" in name.lower():
        return "acidente"
    if "police" in k or "police" in name.lower():
        return "policia"
    if "roadwork" in k or "roadwork" in name.lower() or "works" in k:
        return "obras"
    if "debris" in k:
        return "detritos"
    return k or "incidente"


def fetch_live(server="europe1"):
    """Devolve jogadores e incidentes já convertidos para lon/lat."""
    query = "" if server == "europe1" else "?server=" + server
    raw = _get("/api/live" + query, timeout=6.0)
    players = []
    for p in raw.get("players") or []:
        try:
            lon, lat = to_lonlat(float(p["x"]), float(p["z"]))
        except (KeyError, TypeError, ValueError):
            continue
        players.append({
            "id": p.get("id"),
            "name": str(p.get("name") or "?").strip(),
            "lon": lon, "lat": lat,
            "speed": float(p.get("speed") or 0),
            "ghost": bool(p.get("ghost")),
            "age": int(p.get("age") or 0),
            "coach": str(p.get("v") or "") == "coach",
            "truck": str(p.get("v") or "") == "truck",
            "heading": p.get("h"),
            "lights": p.get("l"),
        })
    events = []
    for e in raw.get("events") or []:
        try:
            lon, lat = to_lonlat(float(e["x"]), float(e["z"]))
        except (KeyError, TypeError, ValueError):
            continue
        name = str(e.get("name") or "Incidente")
        events.append({
            "id": e.get("id"),
            "name": name,
            "place": name.split(" near ", 1)[1] if " near " in name else "",
            "kind": _event_kind(name, e.get("kind")),
            "lon": lon, "lat": lat,
        })
    return {
        "ok": True,
        "server": server,
        "online": bool(raw.get("online")),
        "players": players,
        "events": events,
        "stamp": time.time(),
    }


# ------------------------------------------------------------------ poller
class Feed:
    """Busca o mapa ao vivo numa thread propria; a interface só le snapshots."""

    def __init__(self, interval=1.3, servers_every=12.0):
        self.interval = interval
        self.servers_every = servers_every
        self._lock = threading.Lock()
        self._server = "europe1"
        self._state = {"ok": False, "online": False, "players": [], "events": [],
                       "servers": [], "server": "europe1", "stamp": 0.0, "error": "a ligar"}
        self._running = False
        self._thread = None
        self._servers_at = 0.0

    # -- ciclo
    def start(self, server=None):
        if server:
            self._server = server
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="haulmp-feed", daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def set_server(self, server):
        with self._lock:
            if server == self._server:
                return
            self._server = server
            self._state = dict(self._state, players=[], events=[], server=server, ok=False,
                               error="a mudar de servidor")

    @property
    def server(self):
        return self._server

    def snapshot(self):
        with self._lock:
            return dict(self._state)

    def _store(self, **kw):
        with self._lock:
            self._state = dict(self._state, **kw)

    def _loop(self):
        while self._running:
            t0 = time.time()
            server = self._server
            try:
                data = fetch_live(server)
                data["error"] = None
                self._store(**data)
            except Exception as exc:  # rede em baixo, servico offline, JSON invalido
                msg = "sem resposta do map.haulmp.com"
                if isinstance(exc, urllib.error.HTTPError):
                    msg = f"HaulMP respondeu {exc.code}"
                elif isinstance(exc, urllib.error.URLError):
                    msg = "sem ligacao ao HaulMP"
                self._store(ok=False, online=False, error=msg)
            if time.time() - self._servers_at > self.servers_every:
                self._servers_at = time.time()
                try:
                    self._store(servers=fetch_servers())
                except Exception:
                    pass
            delay = self.interval - (time.time() - t0)
            time.sleep(max(0.25, delay))


def nearest_city(lon, lat, cities):
    """Cidade mais proxima de um ponto (usa a mesma escala cos(lat) do mapa)."""
    best, bestd = None, None
    k = math.cos(math.radians(lat)) or 1.0
    for c in cities:
        dx = (c["lon"] - lon) * k
        dy = c["lat"] - lat
        d = dx * dx + dy * dy
        if bestd is None or d < bestd:
            best, bestd = c, d
    return best
