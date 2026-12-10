"""Painel de conquistas de camiao usado na aba Cargas & camioes."""
from __future__ import annotations

import tkinter as tk

from busroute import achievements as ACH
from busroute import trucks as TK

from . import theme as T
from .widgets import ScrollFrame

TRUCK_GROUPS = (2, 3)


def is_truck_row(row):
    """Conquistas que se fazem de camiao (Cargas Pesadas, Especiais, Jobs)."""
    group = row.get("group", row.get("g"))
    key = str(row.get("key") or row.get("k", ""))
    return group in TRUCK_GROUPS or key.startswith(("hc_", "st_", "job_", "quick_", "be_"))


def job_plan_hint(row):
    """Sugestao de trabalho para uma conquista do catalogo de camiao."""
    key = str(row.get("key") or row.get("k", ""))
    if key.startswith("st_"):
        return {"job_type": "special"}
    if key.startswith("hc_"):
        return {"job_type": "heavy"}
    if key == "be_istanbul_jobs":
        return {"job_type": "freight", "origin": "istanbul"}
    if key == "job_no_ferry":
        return {"job_type": "freight", "min_km": 2200}
    if key == "job_15_companies":
        return {"job_type": "quick"}
    if key.startswith("job_"):
        return {"job_type": "freight"}
    return {"job_type": "freight"}


class TruckAchievements(tk.Frame):
    """Duas listas: o que este trabalho ajuda e o que falta no catalogo.

    Recebe as linhas prontas (key, nome, progresso, dica) para nao depender
    de o leitor de conquistas ter respondido a tempo.
    """

    def __init__(self, master, on_open=None, on_jump=None, snapshot_provider=None):
        super().__init__(master, bg=T.PANEL)
        self.on_open = on_open          # abre a aba Conquistas
        self.on_jump = on_jump          # pede um trabalho para uma conquista
        self.snapshot_provider = snapshot_provider
        self._ach = None
        self._build()

    def _label(self, master, text, size=7.5, color=None, weight="bold", **kw):
        return tk.Label(master, text=text, bg=master.cget("bg"), fg=color or T.DIM,
                        font=T.font(size, weight), **kw)

    def _build(self):
        head = tk.Frame(self, bg=T.PANEL)
        head.pack(fill="x", padx=14, pady=(12, 0))
        self._label(head, "CONQUISTAS DE CAMIAO", 7, T.DIM).pack(side="left")
        self.count = self._label(head, "", 8, T.AMBER, "bold")
        self.count.pack(side="right")

        self.hits_head = self._label(self, "Este trabalho ajuda", 9.5, T.TXT, "bold")
        self.hits_head.pack(anchor="w", padx=14, pady=(8, 2))
        self.hits = ScrollFrame(self, bg=T.PANEL, height=150)
        self.hits.pack(fill="x", padx=(10, 4))
        self.empty = self._label(self, "Gera um trabalho para ver as conquistas.",
                                8, T.MUTED, "normal", justify="left", wraplength=250)
        self.empty.pack(anchor="w", padx=14, pady=(4, 0))

        self._label(self, "Melhor trabalho que falta", 9.5, T.TXT, "bold").pack(
            anchor="w", padx=14, pady=(12, 2))
        self.nexts = ScrollFrame(self, bg=T.PANEL, height=170)
        self.nexts.pack(fill="both", expand=True, padx=(10, 4), pady=(0, 6))

        foot = tk.Frame(self, bg=T.PANEL)
        foot.pack(fill="x", padx=14, pady=(0, 12))
        self.open_btn = self._link(foot, "Abrir aba Conquistas", self._open)
        self.open_btn.pack(side="left")

    def _link(self, master, text, command):
        lbl = self._label(master, text, 8, T.AMBER2, "bold", cursor="hand2")
        lbl.bind("<Button-1>", lambda e: command())
        return lbl

    def _open(self):
        if callable(self.on_open):
            self.on_open()

    def clear(self, frame):
        for child in frame.inner.winfo_children():
            child.destroy()

    def set(self, job_hits, snapshot=None, plan=None):
        """job_hits: lista {key, reason}; snapshot: Snapshot das conquistas."""
        self.clear(self.hits)
        self.clear(self.nexts)
        rows = {}
        if snapshot is not None:
            raw = getattr(snapshot, "rows", None) or {}
            rows = raw if isinstance(raw, dict) else {r["key"]: r for r in raw}
            self._ach = snapshot
        done = 0
        total = 0
        for row in rows.values():
            if is_truck_row(row):
                total += 1
                done += 1 if row.get("done") else 0
        self.count.configure(text=("%d/%d feitas" % (done, total)) if total else "sem leitura")
        hits = list(job_hits or [])
        self.empty.pack_forget() if hits else self.empty.pack(anchor="w", padx=14, pady=(4, 0))
        for i, hit in enumerate(hits[:14]):
            meta = ACH.BY_KEY.get(hit.get("key"))
            name = meta["n"] if meta else str(hit.get("key"))
            row = tk.Frame(self.hits.inner, bg=T.PANEL)
            row.pack(fill="x", anchor="w", pady=2, padx=4)
            badge = tk.Label(row, text="+", bg=T.mix(T.PANEL, T.GREEN, 0.22), fg=T.GREEN,
                             font=T.font(8, "bold"), width=2)
            badge.pack(side="left", padx=(0, 8))
            txt = tk.Frame(row, bg=T.PANEL)
            txt.pack(side="left", fill="x", expand=True)
            self._label(txt, name, 8.4, T.TXT, "bold").pack(anchor="w")
            why = self._label(txt, str(hit.get("reason") or ""), 7.2, T.MUTED, "normal",
                              justify="left", wraplength=250)
            why.pack(anchor="w", fill="x")
            txt.bind("<Configure>", lambda e, l=why: l.configure(wraplength=max(120, e.width)), add="+")
            if rows and hit.get("key") in rows and rows[hit["key"]].get("done"):
                self._label(row, "feita", 7, T.GREEN, "bold").pack(side="right")

        nxt = []
        if snapshot is not None and hasattr(snapshot, "next_up"):
            try:
                nxt = list(snapshot.next_up(24)) or []
            except Exception:
                nxt = []
        shown = 0
        for row in nxt:
            if not is_truck_row(row):
                continue
            if row.get("done"):
                continue
            shown += 1
            if shown > 10:
                break
            self._next_row(row)
        if plan is not None and shown == 0:
            for row in plan[:6]:
                self._next_row(row)

    def _next_row(self, row):
        item = tk.Frame(self.nexts.inner, bg=T.PANEL)
        item.pack(fill="x", anchor="w", pady=2, padx=4)
        top = tk.Frame(item, bg=T.PANEL)
        top.pack(fill="x")
        self._label(top, str(row.get("name") or row.get("n") or "?"), 8.4, T.TXT, "bold").pack(side="left")
        mx = int(row.get("max") or 0)
        cur = int(row.get("current") or 0)
        if mx > 1:
            self._label(top, "%d/%d" % (cur, mx), 7.5, T.AMBER, "bold").pack(side="right")
        hint = row.get("hint") or row.get("desc") or ""
        if hint:
            lbl = self._label(item, str(hint), 7.2, T.MUTED, "normal", justify="left",
                              wraplength=250, anchor="w")
            lbl.pack(anchor="w", fill="x")
            # acompanha a largura real da coluna: com a janela no minimo o texto
            # era cortado a direita porque 250 fixos nao cabiam nos 239 dados.
            item.bind("<Configure>", lambda e, l=lbl, pad=item.pack_info().get("padx", 0):
                      l.configure(wraplength=max(120, e.width - 2 * int(pad) - 4)), add="+")
        if callable(self.on_jump) and row.get("plan_kind") not in ("nenhum",):
            link = self._link(item, "Gerar trabalho para esta conquista",
                              lambda r=row: self.on_jump(r))
            link.pack(anchor="w", pady=(1, 0))


def catalog_plan_rows():
    """Linhas de reserva quando o save ainda nao chegou (sem progresso)."""
    out = []
    for row in ACH.ACHIEVEMENTS:
        if row["g"] not in TRUCK_GROUPS:
            continue
        hint = ACH.HINTS.get(row["k"], (None, [], ""))[2]
        if not hint:
            for dlc in row.get("dlc") or ():
                if dlc in TK.DLC_HINT:
                    hint = TK.DLC_HINT[dlc]
                    break
        out.append({"key": row["k"], "name": row["n"], "desc": row["d"], "max": row["p"] or 1,
                    "current": 0, "done": False, "group": row["g"],
                    "hint": hint or "Escolhe um trabalho do genero e leva-o ate ao fim.",
                    "plan_kind": "auto"})
    return out
