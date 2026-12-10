"""Leitura em tempo real da telemetria do ETS2 (plugin SCS SDK, MMF SCSTelemetry).

Layout verificado contra scs-telemetry-common.hpp (scs-sdk-plugin). Todas as
zonas do struct batem com os offsets documentados (0/40/500/700/1500/1640/...).
"""
from __future__ import annotations

import ctypes
import struct
import subprocess
import time

MMF_NAME = "Local\\SCSTelemetry"
MMF_SIZE = 32 * 1024
STRUCT_SIZE = 21620

# ---- offsets (bytes) ---------------------------------------------------
OFF = {
    "sdk_active": 0,
    "paused": 4,
    "time": 8,
    "time_abs": 64,             # minutos de jogo
    "planned_km": 100,
    "time_abs_delivery": 88,
    "gear": 504,
    "speed": 948,               # m/s
    "rpm": 952,
    "cruise": 988,
    "fuel": 1000,               # litros
    "fuel_range": 1008,
    "fuel_consumption": 1004,
    "wear_engine": 1036,
    "odometer": 1056,
    "route_distance": 1060,     # metros ate o destino
    "route_time": 1064,
    "speed_limit": 1068,
    "parking_brake": 1566,
    "engine_on": 1576,
    "blinker_left": 1578,
    "blinker_right": 1579,
    "lights_low": 1583,
    "coord_x": 2200,
    "coord_y": 2208,
    "coord_z": 2216,
    "truck_name": 2492,
    "cargo": 2620,
    "city_dst": 2748,
    "company_dst": 2876,
    "city_src": 3004,
    "company_src": 3132,
    "job_market": 3404,
    "job_income": 4000,
    "on_job": 4300,
}

STR_LEN = 64


def _s(buf, off, maxlen=STR_LEN):
    raw = buf[off:off + maxlen].split(b"\x00", 1)[0]
    for enc in ("utf-8", "cp1252"):
        try:
            return raw.decode(enc).strip()
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "replace").strip()


class _TelemetryReader:
    def __init__(self):
        self._handle = None
        self._view = None
        self._last_error = None

    def _open(self):
        if self._view is not None:
            return True
        try:
            k32 = ctypes.windll.kernel32
            k32.OpenFileMappingW.restype = ctypes.c_void_p
            k32.OpenFileMappingW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
            h = k32.OpenFileMappingW(0x0004, False, MMF_NAME)
            if not h:
                return False
            k32.MapViewOfFile.restype = ctypes.c_void_p
            k32.MapViewOfFile.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                                          ctypes.c_uint32, ctypes.c_size_t]
            view = k32.MapViewOfFile(ctypes.c_void_p(h), 0x0004, 0, 0, 0)
            if not view:
                k32.CloseHandle(ctypes.c_void_p(h))
                return False
            self._handle = h
            self._view = view
            return True
        except Exception as exc:  # pragma: no cover - windows only
            self._last_error = str(exc)
            return False

    def read(self):
        if not self._open():
            return None
        buf = ctypes.string_at(self._view, STRUCT_SIZE)
        try:
            active = buf[OFF["sdk_active"]] == 1
            if not active:
                return {"active": False}
            f = lambda k: struct.unpack_from("<f", buf, OFF[k])[0]
            u = lambda k: struct.unpack_from("<I", buf, OFF[k])[0]
            g = lambda k: struct.unpack_from("<i", buf, OFF[k])[0]
            d = lambda k: struct.unpack_from("<d", buf, OFF[k])[0]
            q = lambda k: struct.unpack_from("<Q", buf, OFF[k])[0]
            return {
                "active": True,
                "paused": buf[OFF["paused"]] == 1,
                "time_abs": u("time_abs"),
                "speed": f("speed"),
                "rpm": f("rpm"),
                "gear": g("gear"),
                "cruise": f("cruise"),
                "fuel": f("fuel"),
                "fuel_range": f("fuel_range"),
                "speed_limit": f("speed_limit"),
                "odometer": f("odometer"),
                "route_distance": f("route_distance"),
                "route_time": f("route_time"),
                "planned_km": u("planned_km"),
                "engine_on": buf[OFF["engine_on"]] == 1,
                "parking_brake": buf[OFF["parking_brake"]] == 1,
                "blinker_left": buf[OFF["blinker_left"]] == 1,
                "blinker_right": buf[OFF["blinker_right"]] == 1,
                "lights_low": buf[OFF["lights_low"]] == 1,
                "coord": [round(d("coord_x"), 2), round(d("coord_y"), 2), round(d("coord_z"), 2)],
                "truck": _s(buf, OFF["truck_name"]),
                "cargo": _s(buf, OFF["cargo"]),
                "city_src": _s(buf, OFF["city_src"]),
                "city_dst": _s(buf, OFF["city_dst"]),
                "company_src": _s(buf, OFF["company_src"]),
                "company_dst": _s(buf, OFF["company_dst"]),
                "job_market": _s(buf, OFF["job_market"], 32),
                "job_income": q("job_income"),
                "on_job": buf[OFF["on_job"]] == 1,
            }
        except Exception as exc:  # pragma: no cover
            self._last_error = str(exc)
            return {"active": False}


_reader = _TelemetryReader()
_proc_cache = {"at": 0.0, "running": False, "coaches": False}


def _process_running():
    now = time.time()
    if now - _proc_cache["at"] < 4.0:
        return _proc_cache["running"]
    running = False
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq eurotrucks2.exe", "/NH"],
            capture_output=True, timeout=4,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.decode("cp850", "ignore").lower()
        running = "eurotrucks2" in out
    except Exception:
        running = False
    _proc_cache["at"] = now
    _proc_cache["running"] = running
    return running


def snapshot():
    """Retorna o estado atual da telemetria, com diagnostico."""
    data = _reader.read()
    game = _process_running()
    if data is None:
        return {
            "plugin": False,
            "game": game,
            "active": False,
            "message": "Plugin de telemetria não encontrado",
        }
    if not data.get("active"):
        return {
            "plugin": True,
            "game": game,
            "active": False,
            "message": "Aguardando partida no jogo",
        }
    data.update({"plugin": True, "game": True, "message": "Conectado"})
    return data


def game_time(minutes):
    minutes = int(minutes) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"
