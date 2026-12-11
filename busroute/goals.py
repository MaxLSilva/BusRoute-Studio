# -*- coding: utf-8 -*-
"""Junta o catalogo das conquistas com o estado real do jogador (Steam + save).

Não inventa progresso: cada conquista tem uma fonte ("steam" quando a Steam
registou o desbloqueio, "save" quando o save do jogo prova o requisito,
"estimado" quando só sabemos parte, "desconhecido" quando não ha dados).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

from . import achievements as A
from . import ets2

TRAILER_TYPES = ("machinery", "adr", "container", "refrigerated", "liquid", "fragile",
                  "construction", "bulk")
TRUCK_BRANDS = ("scania", "volvo", "mercedes", "man", "daf", "iveco", "renault")


def magnitude_of(entry):
    """Progresso maximo efetivo da conquista (0 = binaria)."""
    return int(entry.get("p") or 0)


# Os mapas de conquistas usam nomes curtos (fr, gr, ...); a app usa as chaves
# internas dos DLC (france, greece, ...). Aqui ficam os dois alinhados.
_HINT_DLC = {
    "fr": "france",
    "it": "italy",
    "gr": "greece",
    "east": "east",
    "north": "scandinavia",
    "balt": "baltic",
    "balkan_w": "balkans",
    "balkan_e": "blacksea",
    "nordic": "nordic",
    "iberia": "iberia",
    "iceland": "iceland",
    "bus": "dlc_bus",
    "st": "st",
    "hc": "hc",
    "hp": "hp",
}


def _route_hint(entry):
    """(tipo de veiculo, dlcs, nota) sugeridos para uma conquista."""
    kind, dlcs, note = A.HINTS.get(entry["k"], ("auto", [], ""))
    return kind, [_HINT_DLC.get(d, d) for d in dlcs], note


# Contadores do save que provam diretamente certas conquistas.
_SAVE_COUNTER = {
    "drivers_100": "drivers",
    "trailers_100": "trailers",
}


class Snapshot:
    """Estado consolidado: catalogo + Steam + save, pronto para a interface."""

    def __init__(self, steam=None, save=None):
        self.steam = steam if steam is not None else ets2.steam_achievements()
        self.save = save if save is not None else ets2.save_state()
        self.unlocked = dict(self.steam.get("unlocked") or {})
        self.progress = dict(self.steam.get("progress") or {})
        self.known = set(self.steam.get("known") or ())
        self.steam_ok = bool(self.steam.get("ok"))
        self.save_ok = bool(self.save.get("ok"))
        self.rows = [self._row(entry) for entry in A.ACHIEVEMENTS]

    # ------------------------------------------------------------- estado
    def _row(self, entry):
        key = entry["k"]
        maximum = magnitude_of(entry)
        unlocked_ts = self.unlocked.get(key)
        has_value = key in self.progress
        current = int(self.progress.get(key, 0)) if has_value else 0
        source = "desconhecido"
        done = False
        if maximum > 0:
            current = max(0, min(current, maximum))
            # Um valor maximo so conta como feito se a Steam o registou de facto
            # (as conquistas "known" mas sem valor estao a zero).
            if has_value and current >= maximum:
                done = True
                source = "steam"
            elif has_value or key in self.known:
                source = "steam" if has_value else "sem dados"
        else:
            maximum = 1
            current = 0
        if unlocked_ts is not None:
            # A Steam marcou a conquista como obtida: prova suficiente.
            done = True
            current = maximum
            source = "steam"
        proved = self._local_evidence(entry, done, current, maximum)
        if proved:
            origin, local_done, value = proved
            if local_done:
                source = origin
            elif value is not None:
                current = max(current, min(int(value), maximum))
            if origin == "save" and source == "sem dados":
                source = "save"
        return {
            "key": key,
            "name": entry["n"],
            "desc": entry["d"],
            "group": entry["g"],
            "group_label": A.GROUP_LABEL.get(entry["g"], ""),
            "dlcs": list(entry.get("dlc") or []),
            "dlc_labels": A.dlc_labels(entry.get("dlc") or []),
            "max": maximum,
            "current": current,
            "done": done,
            "source": source,
            "unlocked_at": unlocked_ts or 0,
            "hint": _route_hint(entry)[2],
            "plan_kind": _route_hint(entry)[0],
            "plan_dlcs": list(_route_hint(entry)[1]),
            "ratio": 1.0 if done else (current / maximum if maximum else 0.0),
        }
    def _local_evidence(self, entry, done, current, maximum):
        """(fonte, desbloqueada, progresso) provado pelo save do jogo."""
        if not self.save_ok:
            return None
        save = self.save
        key = entry["k"]
        from busroute import data
        garages = save.get("garage_cities") or []
        hq = str(save.get("hq_city") or "").lower()
        hq_cc = ""
        if hq:
            c = data.CITY_BY_ID.get(hq)
            hq_cc = (c or {}).get("country", "")
        # 1) cidades com garagem: acesso/ descoberta de garagens
        if key == "garage_in_every_city" and garages:
            return ("save", False, None)
        if key == "garages_in_hq_country" and garages and hq_cc:
            same = [g for g in garages if (data.CITY_BY_ID.get(g) or {}).get("country") == hq_cc]
            if len(same) >= 30:
                return ("save", True, None)
            return ("save", False, None)
        if key == "garage_in_every_country" and garages:
            pais = {(data.CITY_BY_ID.get(g) or {}).get("country") for g in garages}
            pais.discard("")
            if len(pais) >= 10:
                return ("save", True, None)
        # 2) empresa / condutores
        drivers = save.get("drivers") or 0
        if key in ("big_company", "small_company") and drivers >= 10:
            return ("save", True, None)
        if key == "first_driver" and drivers >= 1:
            return ("save", True, None)
        # 3) viagem longa / paisagens
        job = save.get("job") or {}
        km = float(job.get("km") or 0)
        if key == "long_distance" and km >= 2000:
            return ("save", True, None)
        # 4) progresso que o save conta em bruto
        counter = _SAVE_COUNTER.get(key)
        if counter and maximum:
            val = int(save.get(counter) or 0)
            if val:
                return ("save", done or (maximum and val >= maximum), min(val, maximum or val))
        return None

    # ------------------------------------------------------------ resumo
    def summary(self):
        total = len(self.rows)
        done = sum(1 for r in self.rows if r["done"])
        partial = sum(1 for r in self.rows if not r["done"] and r["current"] > 0)
        return {"total": total, "done": done, "partial": partial, "left": total - done}

    def by_group(self):
        out = {}
        for row in self.rows:
            out.setdefault(row["group"], []).append(row)
        return out

    def next_up(self, limit=6):
        """Conquistas mais proximas de serem concluidas (progresso alto em %)."""
        cand = [r for r in self.rows if not r["done"] and r["max"] > 1 and r["current"] > 0]
        cand.sort(key=lambda r: (-r["ratio"], r["max"]))
        return cand[:limit]


def _sources_key():
    """(mtime, tamanho) dos ficheiros que o Snapshot le; muda quando o jogo grava."""
    try:
        prof = ets2.active_profile()
        paths = [(prof or {}).get("folder"), ets2.save_file(prof)]
    except (OSError, KeyError, TypeError):
        paths = [None, None]
    key = []
    for path in paths:
        try:
            st = os.stat(path)
            key.append((path, st.st_mtime_ns, st.st_size))
        except (OSError, TypeError, ValueError):
            key.append((path, None, None))
    return tuple(key)
# ------------------------------------------------- leitura em segundo plano
# Decifrar o save e contar os ficheiros do perfil gasta segundos de Python puro.
# Com um so processo a interface encravava (o GIL e um so): a leitura corre num
# processo separado e o resultado volta como dicionario JSON.
_READER = {"busy": None, "snapshot": None, "key": None, "error": None,
           "started": 0.0, "out": None, "done": False}

_READER_FLAG = "--busroute-read-goals"

_READER_CODE = r"""
import json, sys
from busroute.goals import Snapshot
snap = Snapshot()
out = {
    "ok": True,
    "summary": snap.summary(),
    "steam_ok": snap.steam_ok,
    "save_ok": snap.save_ok,
    "steam_account": (snap.steam or {}).get("account") or "",
    "profile_name": ((snap.save or {}).get("profile") or {}).get("name") or "",
    "garages": int((snap.save or {}).get("garages") or 0),
    "drivers": int((snap.save or {}).get("drivers") or 0),
    "hq_city": str((snap.save or {}).get("hq_city") or ""),
    "rows": snap.rows,
    "by_group": snap.by_group(),
    "next_up": snap.next_up(6),
}
sys.stdout.write(json.dumps(out, ensure_ascii=True))
"""


class SnapshotSummary:
    """Snapshot vindo do processo leitor: o mesmo resumo, sem decifrar nada aqui."""

    def __init__(self, data):
        self.data = data
        self.rows = data.get("rows") or []
        self.summary_data = data.get("summary") or {}
        self.steam_ok = bool(data.get("steam_ok"))
        self.save_ok = bool(data.get("save_ok"))
        self.steam = {"account": data.get("steam_account") or ""}
        self.save = {"profile": {"name": data.get("profile_name") or ""},
                     "garages": data.get("garages") or 0,
                     "drivers": data.get("drivers") or 0,
                     "hq_city": data.get("hq_city") or ""}

    def summary(self):
        return dict(self.summary_data)

    def by_group(self):
        return dict(self.data.get("by_group") or {})

    def next_up(self, limit=6):
        return list(self.data.get("next_up") or [])[:limit]


def _reader_cmd():
    """Linha de comando do processo leitor.

    Num executavel PyInstaller o sys.executable e o proprio .exe e o codigo
    vive num diretorio temporario: correr "-c" ou usar o cwd do projeto daria
    erro. O proprio executavel reentra-se com a flag e corre o leitor.
    """
    import sys
    if getattr(sys, "frozen", False):
        return [sys.executable, _READER_FLAG]
    return [sys.executable, "-c", _READER_CODE]


def run_reader_if_asked(argv=None):
    """Se fomos lancados pelo app (flag de leitor), escreve o JSON e sai."""
    import sys
    argv = sys.argv if argv is None else argv
    if _READER_FLAG not in argv:
        return False
    import json as _json
    snap = Snapshot()
    out = {
        "ok": True,
        "summary": snap.summary(),
        "steam_ok": snap.steam_ok,
        "save_ok": snap.save_ok,
        "steam_account": (snap.steam or {}).get("account") or "",
        "profile_name": ((snap.save or {}).get("profile") or {}).get("name") or "",
        "garages": int((snap.save or {}).get("garages") or 0),
        "drivers": int((snap.save or {}).get("drivers") or 0),
        "hq_city": str((snap.save or {}).get("hq_city") or ""),
        "rows": snap.rows,
        "by_group": snap.by_group(),
        "next_up": snap.next_up(6),
    }
    sys.stdout.write(_json.dumps(out, ensure_ascii=True))
    sys.stdout.flush()
    return True


def _coletar_leitor(proc):
    """Lê o tubo num fio proprio.

    O JSON das conquistas pode passar os 64 KB do tubo do Windows. Se o fio
    principal só fizesse ``poll()``, o leitor ficava preso a escrever e nunca
    terminava; e ler no fio principal com ``communicate(timeout=...)`` era o
    que engasgava a interface. Assim o fio principal nunca espera.
    """
    try:
        out, _err = proc.communicate()
    except Exception:
        out = None
    if _READER.get("busy") is proc:
        _READER["out"] = out
        _READER["done"] = True


def start_reader(root_dir):
    """Lanca o processo leitor (só depois de root_dir estar no sys.path)."""
    import subprocess
    proc = subprocess.Popen(
        _reader_cmd(), cwd=root_dir,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    _READER.update({"busy": proc, "started": time.monotonic(),
                    "out": None, "done": False})
    threading.Thread(target=_coletar_leitor, args=(proc,), daemon=True).start()


def poll_reader():
    """None enquanto lê; ('ok', SnapshotSummary) ou ('err', motivo) no fim."""
    proc = _READER["busy"]
    if proc is None:
        return None
    if not _READER.get("done"):
        inicio = _READER.get("started") or 0.0
        if inicio and time.monotonic() - inicio > 25.0:
            _READER["busy"] = None
            _READER["done"] = False
            _READER["error"] = "o leitor demorou demasiado"
            try:
                proc.kill()
            except Exception:
                pass
            return ("err", _READER["error"])
        return None
    out = _READER.get("out")
    _READER["busy"] = None
    _READER["done"] = False
    _READER["out"] = None
    if out is None:
        _READER["error"] = "não consegui ler a saída do leitor"
        return ("err", _READER["error"])
    try:
        data = json.loads(out)
        _READER["snapshot"] = SnapshotSummary(data)
        _READER["key"] = _sources_key()
        _READER["error"] = None
        return ("ok", _READER["snapshot"])
    except (ValueError, TypeError) as exc:
        _READER["error"] = "saída ilegivel (%s)" % exc
        return ("err", _READER["error"])


def cached_snapshot():
    """Ultimo snapshot lido (reaproveitado enquanto o save não muda)."""
    snap = _READER["snapshot"]
    if snap is not None and _READER["key"] == _sources_key():
        return snap
    return None
