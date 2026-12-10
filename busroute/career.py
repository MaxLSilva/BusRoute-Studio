# -*- coding: utf-8 -*-
"""Trilhos: progresso guardado entre sessoes (carreira do jogador na app).

So stdlib. O ficheiro vive em %LOCALAPPDATA%\\BusRouteStudio\\career.json e
guarda o que a app ja viu - nao inventa progresso do jogo.
"""
from __future__ import annotations

import json
import os
import tempfile
import time

from . import trucks as TK

MAX_JOBS = 200
COMPANY_BONUS = TK.COMPANY_BONUS


def _blank():
    return {"jobs": 0, "km": 0.0, "profit": 0.0, "xp": 0, "mass": 0.0,
            "companies": [], "cargos": [], "brands": [], "trailers": [],
            "types": [], "streak": 0, "best_streak": 0, "last": 0.0, "recent": []}


class Career:
    """Historico de trabalhos gerados e entregues pela app."""

    def __init__(self, path=None):
        self.path = path
        self.data = _blank()
        if path:
            self._load()

    # ------------------------------------------------------------ disco
    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return
        data = _blank()
        for key, value in raw.items():
            if key in data and isinstance(value, type(data[key])):
                data[key] = value
            elif key in ("companies", "cargos", "brands", "trailers", "types", "recent"):
                if isinstance(raw.get(key), list):
                    data[key] = list(raw[key])
        data["companies"] = [str(c) for c in data["companies"]][:200]
        data["cargos"] = [str(c) for c in data["cargos"]][:200]
        data["brands"] = [str(b) for b in data["brands"]][:32]
        data["trailers"] = [str(t) for t in data["trailers"]][:64]
        data["types"] = [str(t) for t in data["types"]][:16]
        self.data = data

    def save(self):
        if not self.path:
            return False
        folder = os.path.dirname(self.path)
        try:
            os.makedirs(folder, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix="career.", suffix=".json", dir=folder)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
            return True
        except OSError:
            return False

    # ------------------------------------------------------------ leitura
    def summary(self):
        d = self.data
        return {"jobs": d["jobs"], "km": d["km"], "profit": d["profit"], "xp": d["xp"],
                "mass": d["mass"], "companies": len(d["companies"]), "cargos": len(d["cargos"]),
                "brands": len(d["brands"]), "trailers": len(d["trailers"]),
                "types": len(d["types"]), "streak": d["streak"], "best_streak": d["best_streak"]}

    def knows(self, kind, value):
        return value in self.data.get(kind, [])

    # ------------------------------------------------------------ escrita
    def record(self, job, delivered=True):
        """Regista um trabalho. Devolve o que foi novo (para a interface)."""
        d = self.data
        news = {"company": False, "cargo": False, "brand": False, "trailer": False, "type": False,
                "streak": 0, "bonus": 0.0}
        d["jobs"] += 1
        d["km"] = round(d["km"] + float(job.get("total_km") or 0), 1)
        d["profit"] = round(d["profit"] + float(job.get("profit") or 0), 2)
        d["xp"] += int(job.get("xp") or 0)
        d["mass"] = round(d["mass"] + float(job.get("mass_t") or 0), 1)
        d["last"] = time.time()
        for kind, value in (("companies", job.get("shipper")),
                            ("cargos", (job.get("cargo") or {}).get("name")),
                            ("brands", (job.get("truck") or {}).get("brand")),
                            ("trailers", (job.get("trailer") or {}).get("id")),
                            ("types", job.get("job_type"))):
            if not value:
                continue
            if value not in d[kind]:
                d[kind].append(value)
                news[kind[:-1] if kind != "companies" else "company"] = True
                if kind == "companies":
                    news["bonus"] = float(job.get("company_bonus") or 0)
        if delivered and not job.get("late"):
            d["streak"] += 1
            d["best_streak"] = max(d["best_streak"], d["streak"])
        else:
            d["streak"] = 0
        news["streak"] = d["streak"]
        recent = d["recent"]
        recent.insert(0, {"id": job.get("id"), "title": job.get("title"), "km": job.get("total_km"),
                          "profit": job.get("profit"), "type": job.get("job_type"), "when": d["last"]})
        del recent[MAX_JOBS:]
        self.save()
        return news

    def reset(self):
        self.data = _blank()
        self.save()

    def company_reward(self, shipper, base_revenue):
        """Bonus de receita por companhias ja entregues (nao conta a propria)."""
        if not shipper:
            return 0.0
        known = len([c for c in self.data.get("companies", []) if c != shipper])
        return round(float(base_revenue) * min(known, 18) * COMPANY_BONUS, 2)


def company_reward(career, shipper, base_revenue):
    """Bonus de receita por companhias ja entregues (nao repete a primeira)."""
    if not career or not shipper:
        return 0.0
    known = len([c for c in career.data.get("companies", []) if c != shipper])
    return round(base_revenue * min(known, 18) * COMPANY_BONUS, 2)
