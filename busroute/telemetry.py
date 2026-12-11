"""Leitura em tempo real da telemetria do ETS2.

Suporta tres fontes, por ordem de preferencia:

1. Busser (Local\\ETS2BusserTelemetry_v1) - plugin proprio, JSON pronto, inclui
   o autocarro (bus_job) do DLC Coaches. O BusRoute Studio instala-o sozinho.
2. SCS SDK (Local\\SCSTelemetry) - plugin generico scs-sdk-plugin; o layout foi
   verificado contra scs-telemetry-common.hpp (scs-sdk-plugin).
3. HTTP do plugin Busser (/api/telemetry) - usado quando outro programa ja
   ocupa o mapa de memoria partilhada.

Sem OAuth no jogo, porque um plugin que nao carrega nao pode ser detetado:
nesse caso devolve-se o caminho exato da pasta e da biblioteca a colocar la.
"""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import struct
import subprocess
import sys
import time

BUS_Name = "Local\\ETS2BusserTelemetry_v1"
BUS_MAGIC = 0x32535445          # 'ETS2' (little endian: 45 54 53 32)
BUS_HEADER = 24                 # magic u32, version u32, seq i64, length u32, reserved u32
BUS_SIZE = BUS_HEADER + 65536
BUS_DLL = "ets2_busser_telemetry.dll"

MMF_NAME = "Local\\SCSTelemetry"
MMF_SIZE = 32 * 1024
STRUCT_SIZE = 21620

# ---- offsets SCS SDK (bytes) -------------------------------------------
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
HTTP_PORTS = (25555,)


def _s(buf, off, maxlen=STR_LEN):
    raw = buf[off:off + maxlen].split(b"\x00", 1)[0]
    for enc in ("utf-8", "cp1252"):
        try:
            return raw.decode(enc).strip()
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "replace").strip()


# ---------------------------------------------------------------- kernel32
def _k32():
    k = ctypes.windll.kernel32
    k.OpenFileMappingW.restype = ctypes.c_void_p
    k.OpenFileMappingW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
    k.MapViewOfFile.restype = ctypes.c_void_p
    k.MapViewOfFile.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                                ctypes.c_uint32, ctypes.c_size_t]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    k.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
    return k


def _read_mapping(name, size):
    """Le um mapa de memoria partilhado; None se nao existir."""
    try:
        k32 = _k32()
        h = k32.OpenFileMappingW(0x0004, False, name)
        if not h:
            return None
        view = k32.MapViewOfFile(ctypes.c_void_p(h), 0x0004, 0, 0, 0)
        if not view:
            k32.CloseHandle(ctypes.c_void_p(h))
            return None
        try:
            return ctypes.string_at(view, size)
        finally:
            k32.UnmapViewOfFile(ctypes.c_void_p(view))
            k32.CloseHandle(ctypes.c_void_p(h))
    except Exception:  # pragma: no cover - windows only
        return None


# ------------------------------------------------------------- instalacao
def _is_frozen():
    return bool(getattr(sys, "frozen", False))


def _app_dir():
    if _is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bundled_dll():
    """Copia do plugin que viaja com o programa (None se nao existir)."""
    cands = [os.path.join(_app_dir(), "_internal", "assets", BUS_DLL),
             os.path.join(_app_dir(), "assets", BUS_DLL),
             os.path.join(_app_dir(), "_MEIPASS", "assets", BUS_DLL)]
    try:
        import busroute.resources as res  # opcional
        p = getattr(res, "BUS_PLUGIN_DLL", None)
        if p:
            cands.insert(0, p)
    except Exception:
        pass
    for path in cands:
        try:
            if path and os.path.isfile(path) and os.path.getsize(path) > 4096:
                return path
        except OSError:
            continue
    return None


_STEAM_KEYS = (
    (r"HKLM:\SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
    (r"HKLM:\SOFTWARE\Valve\Steam", "InstallPath"),
    (r"HKCU:\Software\Valve\Steam", "SteamPath"),
)
_GAME_DIR = "steamapps\\common\\Euro Truck Simulator 2"
_DRIVES = "CDEFGHIJKLMNOPQRSTUVWXYZ"


def _reg(path, name):
    try:
        import winreg
        root, sub = path.split("\\", 1)
        hive = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER}[root]
        with winreg.OpenKey(hive, sub) as key:
            return winreg.QueryValueEx(key, name)[0]
    except Exception:
        return None


def _libraries(steam):
    """Pastas de biblioteca (a raiz do Steam + libraryfolders.vdf)."""
    out = []
    if steam:
        out.append(steam.replace("/", "\\"))
        vdf = os.path.join(steam.replace("/", "\\"), "steamapps", "libraryfolders.vdf")
        try:
            with open(vdf, "r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    parts = line.strip().split('"')
                    if len(parts) >= 4 and parts[1] == "path":
                        out.append(parts[3].replace("\\\\", "\\"))
        except OSError:
            pass
    seen, uniq = set(), []
    for p in out:
        k = p.lower().rstrip("\\")
        if k and k not in seen:
            seen.add(k)
            uniq.append(p)
    return uniq


def find_game_dirs():
    """Pastas do ETS2 (onde vive o executavel do jogo)."""
    dirs = []
    steam = _reg(*_STEAM_KEYS[0]) or _reg(*_STEAM_KEYS[1]) or _reg(*_STEAM_KEYS[2])
    for lib in _libraries(steam):
        d = os.path.join(lib, _GAME_DIR)
        if os.path.isdir(d):
            dirs.append(d)
    # ainda que a Steam falte, tenta as unidades habituais
    for letter in _DRIVES:
        for lib in (f"{letter}:\\SteamLibrary", f"{letter}:\\Games\\SteamLibrary",
                    f"{letter}:\\Steam"):
            d = os.path.join(lib, _GAME_DIR)
            if os.path.isdir(d) and d not in dirs:
                dirs.append(d)
        if len(dirs) > 6:
            break
    return dirs


def plugins_dir(game_dir):
    return os.path.join(game_dir, "bin", "win_x64", "plugins")


def installed_dlls():
    out = []
    for g in find_game_dirs():
        p = os.path.join(plugins_dir(g), BUS_DLL)
        if os.path.isfile(p):
            out.append(p)
    return out


def install(dll=None, force=False):
    """Copia o plugin para bin/win_x64/plugins do ETS2. Devolve o caminho ou None."""
    src = dll or bundled_dll()
    if not src or not os.path.isfile(src):
        return None
    for game in find_game_dirs():
        dst_dir = plugins_dir(game)
        dst = os.path.join(dst_dir, BUS_DLL)
        try:
            if (not force and os.path.isfile(dst)
                    and os.path.getsize(dst) == os.path.getsize(src)):
                return dst
            os.makedirs(dst_dir, exist_ok=True)
            tmp = dst + ".novo"
            shutil.copyfile(src, tmp)
            os.replace(tmp, dst)
            return dst
        except PermissionError:
            # o jogo esta a usar o ficheiro: fica para a proxima
            if os.path.isfile(dst):
                return dst
            return None
        except OSError:
            continue
    return None


# ------------------------------------------------------------- processos
_proc_cache = {"at": 0.0, "running": False}


def _process_running():
    now = time.time()
    if now - _proc_cache["at"] < 12.0:
        return _proc_cache["running"]
    running = False
    try:
        # A mesma fotografia de processos do launcher: ~3 ms em vez dos
        # 0,6-1,2 s que o tasklist levava a arrancar a cada 12 segundos.
        from . import launcher
        running = bool(launcher.running_processes(ttl=12.0).get("eurotrucks2.exe"))
    except Exception:
        try:
            out = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq eurotrucks2.exe", "/NH"],
                capture_output=True, timeout=4,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout
            txt = out.decode("cp850", "ignore") if isinstance(out, bytes) else str(out)
            running = "eurotrucks2" in txt.lower()
        except Exception:
            running = False
    _proc_cache["at"] = now
    _proc_cache["running"] = running
    return running


# ---------------------------------------------------------------- fontes
def parse_busser_block(buf):
    """Descodifica o bloco de memoria do plugin Busser.

    O plugin escreve a sequencia + comprimento e so depois o JSON (bytes nao
    usados ficam a 0xEE do CreateFileMapping), por isso um bloqueio de leitura
    aparece como JSON partido: vale mais tentar de novo do que falhar.
    """
    if not buf or len(buf) < BUS_HEADER:
        return None
    magic, _ver, _seq, length, _res = struct.unpack_from("<IIqII", buf, 0)
    if magic != BUS_MAGIC or not 2 <= length <= 65536 or length > len(buf) - BUS_HEADER:
        return None
    raw = buf[BUS_HEADER:BUS_HEADER + length]
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _read_busser_mmf():
    return parse_busser_block(_read_mapping(BUS_Name, BUS_SIZE))


def _read_busser_http(timeout=0.6):
    try:
        import http.client
        for port in HTTP_PORTS:
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
                conn.request("GET", "/api/telemetry")
                resp = conn.getresponse()
                body = resp.read(131072)
                conn.close()
                if resp.status == 200:
                    data = json.loads(body.decode("utf-8", "replace"))
                    if isinstance(data, dict) and data.get("schema") == "ets2-busser-telemetry/1":
                        return data
            except Exception:
                continue
    except Exception:
        pass
    return None


def _busser_to_snapshot(data, source):
    truck = data.get("truck") or {}
    nav = data.get("navigation") or {}
    world = data.get("world") or {}
    job = bool(data.get("jobActive"))
    active = bool(data.get("gameConnected")) and not bool(data.get("paused"))
    snap = {
        "active": active,
        "paused": bool(data.get("paused")),
        "source": source,
        "plugin_name": "Busser Telemetry",
        "speed": float(truck.get("speedMps") or 0.0),
        "rpm": 0.0,
        "gear": int(truck.get("gear") or 0),
        "fuel": float(truck.get("fuel") or 0.0),
        "fuel_capacity": float(truck.get("fuelCapacity") or 0.0),
        "speed_limit": float(nav.get("speedLimitKph") or 0.0) / 3.6,
        "odometer": float(truck.get("odometerKm") or 0.0),
        "route_distance": float(nav.get("distanceKm") or 0.0) * 1000.0,
        "route_time": float(nav.get("timeSec") or 0.0),
        "parking_brake": bool(truck.get("parkBrake")),
        "engine_on": not bool(truck.get("parkBrake")),
        "blinker_left": bool(truck.get("blinkerLeft")),
        "blinker_right": bool(truck.get("blinkerRight")),
        "lights_low": bool(truck.get("lowBeam")),
        "coord": [float(world.get("x") or 0.0), float(world.get("y") or 0.0),
                  float(world.get("z") or 0.0)],
        "truck": "Autocarro (Coaches)" if job else "Veículo do jogo",
        "cargo": "",
        "city_src": data.get("sourceCity") or "",
        "city_dst": data.get("destinationCity") or "",
        "company_src": data.get("sourceCompany") or "",
        "company_dst": data.get("destinationCompany") or "",
        "job_market": "",
        "job_income": 0,
        "on_job": job,
    }
    return snap


def _read_scs(buf):
    try:
        if len(buf) < STRUCT_SIZE or buf[OFF["sdk_active"]] != 1:
            return None
        f = lambda k: struct.unpack_from("<f", buf, OFF[k])[0]
        u = lambda k: struct.unpack_from("<I", buf, OFF[k])[0]
        g = lambda k: struct.unpack_from("<i", buf, OFF[k])[0]
        d = lambda k: struct.unpack_from("<d", buf, OFF[k])[0]
        q = lambda k: struct.unpack_from("<Q", buf, OFF[k])[0]
        return {
            "active": True,
            "source": "scs",
            "plugin_name": "SCS SDK",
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
    except Exception:  # pragma: no cover
        return None


_http_at = {"at": 0.0}
_http_ok = {"ok": False}


def read_raw():
    """(snap, plugin_presente) da melhor fonte disponivel."""
    data = _read_busser_mmf()
    if data is not None:
        return _busser_to_snapshot(data, "busser"), True
    buf = _read_mapping(MMF_NAME, STRUCT_SIZE)
    if buf is not None:
        return _read_scs(buf), True
    # HTTP so de 3 em 3 segundos (evita custo quando nao ha servidor)
    now = time.time()
    if now - _http_at["at"] > 3.0:
        _http_at["at"] = now
        data = _read_busser_http()
        _http_ok["ok"] = data is not None
        if data is not None:
            _http_at["data"] = data
    if _http_ok["ok"] and _http_at.get("data"):
        return _busser_to_snapshot(_http_at["data"], "busser-http"), True
    return None, False


def _setup_instructions():
    dll = bundled_dll()
    games = find_game_dirs()
    dst = os.path.join(plugins_dir(games[0]), BUS_DLL) if games else None
    return {
        "dll_src": dll,
        "dll_dst": dst,
        "game_found": bool(games),
        "game_dir": games[0] if games else None,
        "installed": bool(installed_dlls()),
    }


def snapshot():
    """Retorna o estado atual da telemetria, com diagnostico neutro."""
    snap, present = read_raw()
    game = _process_running()
    if not present:
        info = _setup_instructions()
        return {
            "plugin": False,
            "game": game,
            "active": False,
            "message": "Telemetria pronta a instalar",
            "setup": info,
        }
    if snap is None or not snap.get("active"):
        out = {"plugin": True, "game": game, "active": False,
               "message": "Plugin pronto · aguardando o jogo" if game else "Plugin pronto · jogo fechado",
               "source": (snap or {}).get("source", "busser")}
        if snap and snap.get("paused"):
            out["message"] = "Jogo em pausa"
        return out
    snap.update({"plugin": True, "game": True, "message": "Conectado"})
    return snap


def game_time(minutes):
    minutes = int(minutes) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"
