"""Aba Cargas & camioes: mercado de trabalho, rota, conquistas e exportacao."""
from __future__ import annotations

import os
import time
import tkinter as tk

from busroute import achievements as ACH
from busroute import trucks as TK
from busroute.data import CITY_BY_ID, cities_for_dlcs
from busroute.truckrouter import plan_job, random_job

from . import theme as T
from .mapview import MapView
from .truckach import TruckAchievements, catalog_plan_rows, is_truck_row, job_plan_hint
from .widgets import (Bar, ChoiceDialog, ComboButton, Pill, RBtn, ScrollFrame, Segmented,
                       Slider, Switch, Toast)

STYLE_LABEL = {"rapida": "Rápida", "cenica": "Cénica", "economica": "Económica"}
STYLE_NOTE = {
    "rapida": "autoestrada e tempo: chega mais cedo, gasta mais portagens.",
    "cenica": "estradas secundarias: menos portagens, mais tempo ao volante.",
    "economica": "o mais curto em km; ideal quando o prazo aperta e o combustivel pesa.",
}
COST_LABEL = {"fuel": "Combustivel", "tolls": "Portagens", "maint": "Manutencao",
              "escort": "Escolta", "adblue": "AdBlue", "other": "Outros"}
JOB_COLOR_NAMES = {"quick": "CYAN",
 "freight": "AMBER", "cargo": "AMBER2", "heavy": "ORANGE",
              "special": "RED"}


def fmt(n, d=0):
    s = f"{n:,.{d}f}"
    int_part, _, dec_part = s.partition(".")
    int_part = int_part.replace(",", ".")
    return f"{int_part},{dec_part}" if dec_part else int_part


def eur(n):
    return "€" + fmt(round(n))


def _clamp(text, limit=44):
    text = str(text)
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _levels(job):
    return {level for level, _text in job.get("warnings") or []}


def best_of(candidates):
    """Melhor trabalho da lista: lucro por km, menos avisos graves e prazos."""
    score = lambda j: (j["profit_per_km"] * 1000 - 260 * len(_levels(j)) - (60 if j["urgent"] else 0))
    return max(candidates, key=score) if candidates else None


class TruckView(tk.Frame):
    """Formulario + mapa + bilhete + conquistas de um trabalho de carga."""

    def __init__(self, master, settings, save, pick_city, toast, export_dir,
                 on_achievements=None, snapshot_provider=None, career=None):
        super().__init__(master, bg=T.BG)
        self.settings = settings
        self.save = save
        self.pick_city = pick_city
        self.toast = toast
        self.export_dir = export_dir
        self.on_achievements = on_achievements
        self.snapshot_provider = snapshot_provider
        self.career = career
        self.job = None
        self._inner = None
        self._alive = True
        self._after = None
        self.bind("<Destroy>", self._on_destroy)
        self._fix_cities()
        self._build()
        self.generate(silent=True)
        # A leitura das conquistas chega depois: repinta uma vez, sem bloquear.
        self._after = self.after(400, self._late_achievements)

    # ------------------------------------------------------------ ciclo
    def _on_destroy(self, event):
        if event.widget is self:
            self._alive = False
            if self._after is not None:
                try:
                    self.after_cancel(self._after)
                except Exception:
                    pass
                self._after = None

    def _late_achievements(self):
        self._after = None
        if not self._alive:
            return
        self._render_achievements()

    def alive(self):
        if not self._alive:
            return False
        try:
            return bool(self.winfo_exists())
        except tk.TclError:
            return False

    # ---------------------------------------------------------- estado
    def _owned_ids(self):
        return [c["id"] for c in cities_for_dlcs(tuple(self.settings.get("dlcs") or ["base"]))]

    def _fix_cities(self):
        owned = self._owned_ids()
        if len(owned) < 2:
            return
        if self.settings.get("truck_origin") not in owned:
            self.settings["truck_origin"] = owned[0]
        if (self.settings.get("truck_dest") not in owned
                or self.settings.get("truck_dest") == self.settings.get("truck_origin")):
            self.settings["truck_dest"] = next(c for c in owned if c != self.settings["truck_origin"])
        stops = [s for s in (self.settings.get("truck_stops") or []) if s in owned]
        stops = [s for s in stops if s not in (self.settings.get("truck_origin"),
                                               self.settings.get("truck_dest"))]
        self.settings["truck_stops"] = stops

    def on_dlcs_changed(self):
        self._fix_cities()
        self.save()
        self._rebuild_mass()
        self._sync_combos()
        self._sync_type()
        self.generate(silent=True)

    # ----------------------------------------------------------- util
    def _panel(self, master, bg=None):
        bg = bg or T.PANEL
        outer = tk.Frame(master, bg=T.LINE)
        inner = tk.Frame(outer, bg=bg)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        return outer, inner

    def _label(self, master, text, size=7.5, color=None, weight="bold", **kw):
        return tk.Label(master, text=text, bg=master.cget("bg"), fg=color or T.DIM,
                        font=T.font(size, weight), **kw)

    def _type(self):
        jt = self.settings.get("truck_job_type", "freight")
        return jt if jt in TK.JOB_TYPE_LABEL else "freight"

    def _truck(self):
        return TK.truck(self.settings.get("truck_model", "scania_r"))

    def _trailer(self):
        tid = self.settings.get("truck_trailer", "curtainsider")
        jt = self._type()
        # carga pesada e transporte especial escolhem o reboque pela carga
        if jt in ("heavy", "special"):
            tid = TK.trailer_for_job(jt, tid)
            self.settings["truck_trailer"] = tid
        return TK.trailer(tid)

    def _cargos(self):
        return TK.cargos_for_job(self._type(), self._trailer()["id"])

    def _cargo(self):
        cargos = self._cargos()
        name = self.settings.get("truck_cargo")
        for cargo in cargos:
            if cargo["name"] == name:
                return cargo
        chosen = cargos[0]
        self.settings["truck_cargo"] = chosen["name"]
        return chosen

    def _chain(self):
        if self._type() in ("heavy", "special"):
            return "single"
        chain = self.settings.get("truck_chain", "single")
        return chain if chain in TK.CHAIN_CAPACITY else "single"

    def _capacity(self):
        return self._trailer()["capacity"] * TK.CHAIN_CAPACITY.get(self._chain(), 1.0)

    def _mass(self):
        try:
            return float(self.settings.get("truck_mass", self._cargo()["t"]))
        except (TypeError, ValueError):
            return float(self._cargo()["t"])

    def _edition(self):
        edition = self.settings.get("truck_edition", "standard")
        return edition if edition in TK.editions_for(self._truck()["id"]) else "standard"

    def _accessories(self):
        wanted = set(self.settings.get("truck_acc") or [])
        return [a["id"] for a in TK.ACCESSORIES if a["id"] in wanted]

    # ------------------------------------------------------------ build
    def _build(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_columnconfigure(0, minsize=320)
        self.grid_columnconfigure(2, minsize=326)
        self.grid_rowconfigure(0, weight=1)
        self._build_form()
        self._build_center()
        self._build_right()
        self._sync_combos()
        self._sync_type()

    def _build_form(self):
        outer, form = self._panel(self)
        outer.grid(row=0, column=0, sticky="ns", padx=(0, 14))
        scroller = ScrollFrame(form, bg=T.PANEL, width=286)
        scroller.pack(fill="both", expand=True, padx=(16, 8), pady=(12, 10))
        form = scroller.inner

        self._label(form, "TIPO DE TRABALHO").pack(anchor="w")
        opts = [(key, TK.JOB_TYPES_SHORT.get(key, label)) for key, label, _note in TK.JOB_TYPES]
        self.seg_type = Segmented(form, opts, value=self._type(), command=self._on_type,
                                  height=30, bg=T.PANEL, font=T.font(8, "bold"))
        self.seg_type.pack(fill="x", pady=(5, 3))
        self.type_note = self._label(form, "", 7.4, T.MUTED, "normal", justify="left",
                                     wraplength=262, anchor="w")
        self.type_note.pack(fill="x", pady=(0, 8))

        self._label(form, "ORIGEM").pack(anchor="w")
        self.combo_origin = ComboButton(form, command=lambda: self.pick_city("truck_origin", self._on_city))
        self.combo_origin.pack(fill="x", pady=(5, 4))
        RBtn(form, text="⇅  Trocar origem / destino", command=self._swap, height=26, radius=8,
             fill=T.mix(T.PANEL, "#ffffff", 0.04), hover=T.RAISE, fg=T.MUTED,
             font=T.font(8, "bold"), padx=10).pack(anchor="w", pady=(0, 4))
        self._label(form, "DESTINO").pack(anchor="w")
        self.combo_dest = ComboButton(form, command=lambda: self.pick_city("truck_dest", self._on_city))
        self.combo_dest.pack(fill="x", pady=(5, 6))

        head = tk.Frame(form, bg=T.PANEL)
        head.pack(fill="x")
        self._label(head, "PARAGENS").pack(side="left")
        self.stops_lbl = self._label(head, "nenhuma", 7.5, T.MUTED, "normal")
        self.stops_lbl.pack(side="right")
        self.combo_stops = ComboButton(form, command=self._pick_stops)
        self.combo_stops.pack(fill="x", pady=(5, 6))

        self._label(form, "CAMIAO").pack(anchor="w")
        self.combo_truck = ComboButton(form, command=self._pick_truck)
        self.combo_truck.pack(fill="x", pady=(5, 4))
        self.edition_host = tk.Frame(form, bg=T.PANEL)
        self.edition_host.pack(fill="x", pady=(0, 6))
        self.combo_acc = ComboButton(form, command=self._pick_accessories)
        self.combo_acc.pack(fill="x", pady=(0, 6))

        self._label(form, "REBOQUE").pack(anchor="w")
        self.combo_trailer = ComboButton(form, command=self._pick_trailer)
        self.combo_trailer.pack(fill="x", pady=(5, 6))

        self._label(form, "CARGA").pack(anchor="w")
        self.combo_cargo = ComboButton(form, command=self._pick_cargo)
        self.combo_cargo.pack(fill="x", pady=(5, 6))

        mhead = tk.Frame(form, bg=T.PANEL)
        mhead.pack(fill="x")
        self._label(mhead, "CARGA (t)").pack(side="left")
        self.mass_lbl = self._label(mhead, "", 9, T.AMBER, "bold")
        self.mass_lbl.pack(side="right")
        self.mass_host = tk.Frame(form, bg=T.PANEL)
        self.mass_host.pack(fill="x", pady=(2, 7))
        self.mass_slider = None
        self._rebuild_mass()

        self._label(form, "COMBINACAO").pack(anchor="w")
        self.seg_chain = Segmented(form, [(k, TK.CHAIN_LABEL[k]) for k in ("single", "double", "hct")],
                                   value=self._chain(), command=self._on_chain, height=30, bg=T.PANEL)
        self.seg_chain.pack(fill="x", pady=(5, 6))

        self._label(form, "PERFIL").pack(anchor="w")
        self.seg_style = Segmented(form, [(k, STYLE_LABEL[k]) for k in ("rapida", "cenica", "economica")],
                                   value=self.settings.get("truck_style", "rapida"),
                                   command=self._on_style, height=30, bg=T.PANEL)
        self.seg_style.pack(fill="x", pady=(5, 6))

        row = tk.Frame(form, bg=T.PANEL)
        row.pack(fill="x")
        self._label(row, "PARTIDA").pack(side="left")
        self.entry_depart = tk.Entry(row, width=6, bg=T.PANEL2, fg=T.TXT, insertbackground=T.TXT,
                                     relief="flat", justify="center", font=T.mono_font(10.5, "bold"),
                                     highlightthickness=1, highlightbackground=T.LINE2,
                                     highlightcolor=T.AMBER)
        self.entry_depart.insert(0, self.settings.get("truck_depart", "08:00"))
        self.entry_depart.pack(side="right", ipady=4)
        self.entry_depart.bind("<FocusOut>", self._normalize_depart)
        self.entry_depart.bind("<Return>", self._normalize_depart)

        switches = tk.Frame(form, bg=T.PANEL)
        switches.pack(fill="x", pady=(9, 6))
        self.sw_urgent = Switch(switches, "Urgente", bool(self.settings.get("truck_urgent")),
                                self._on_urgent, bg=T.PANEL)
        self.sw_urgent.pack(side="left")
        self.sw_own = Switch(switches, "Reboque proprio", bool(self.settings.get("truck_own", True)),
                             self._on_own, bg=T.PANEL)
        self.sw_own.pack(side="left", padx=(6, 0))

        self.gen_btn = RBtn(form, text="Gerar trabalho", command=self.generate, height=42, radius=12,
                            fill=T.AMBER, hover=T.AMBER2, fg=T.ON_ACCENT, font=T.font(10.5, "bold"))
        self.gen_btn.pack(fill="x", pady=(8, 6))
        actions = tk.Frame(form, bg=T.PANEL)
        actions.pack(fill="x")
        self.rand_btn = RBtn(actions, text="Sorteado", command=self._random, height=32, radius=9,
                             fill=T.mix(T.PANEL, "#ffffff", 0.05), hover=T.RAISE, fg=T.MUTED,
                             font=T.font(8.4, "bold"), width=112)
        self.rand_btn.pack(side="left")
        self.offers_btn = RBtn(actions, text="3 propostas", command=self._offers, height=32, radius=9,
                               fill=T.mix(T.PANEL, "#ffffff", 0.05), hover=T.RAISE, fg=T.MUTED,
                               font=T.font(8.4, "bold"), width=112)
        self.offers_btn.pack(side="right")

    def _build_center(self):
        center = tk.Frame(self, bg=T.BG)
        center.grid(row=0, column=1, sticky="nsew")
        center.grid_columnconfigure(0, weight=1)
        center.grid_rowconfigure(0, weight=1)
        outer, inner = self._panel(center)
        outer.grid(row=0, column=0, sticky="nsew", pady=(0, 12))
        top = tk.Frame(inner, bg=T.PANEL)
        top.pack(fill="x", padx=16, pady=(14, 8))
        left = tk.Frame(top, bg=T.PANEL)
        left.pack(side="left", fill="x", expand=True)
        self.map_title = self._label(left, "—", 15, T.TXT, "bold")
        self.map_title.pack(anchor="w")
        self.map_sub = self._label(left, "", 8.2, T.MUTED, "normal", justify="left", anchor="w")
        self.map_sub.pack(anchor="w", pady=(2, 0))
        self.map_badge = Pill(top, text="", height=28, radius=14, fill=T.mix(T.PANEL, T.AMBER, 0.16),
                              fg=T.AMBER2, font=T.mono_font(9, "bold"), padx=12)
        self.map_badge.pack(side="right")
        self.map = MapView(inner, bg=T.PANEL, height=220)
        self.map.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        outer2, bottom = self._panel(center)
        outer2.grid(row=1, column=0, sticky="nsew")
        head = tk.Frame(bottom, bg=T.PANEL)
        head.pack(fill="x", padx=16, pady=(12, 4))
        self._label(head, "ITINERARIO", 10, T.TXT, "bold").pack(side="left")
        self.itin_sub = self._label(head, "", 8, T.MUTED, "normal")
        self.itin_sub.pack(side="right")
        wrap = tk.Frame(bottom, bg=T.PANEL)
        wrap.pack(fill="both", expand=True, padx=(10, 0), pady=(0, 8))
        self.itin_canvas = tk.Canvas(wrap, bg=T.PANEL, highlightthickness=0, bd=0)
        self.itin_canvas.pack(side="left", fill="both", expand=True)
        self.itin_bar = tk.Canvas(wrap, width=6, bg=T.PANEL, highlightthickness=0, bd=0)
        self.itin_bar.pack(side="right", fill="y", padx=(2, 4))
        self.itin_thumb = self.itin_bar.create_rectangle(1, 0, 6, 40, fill=T.LINE2, outline="")
        self.itin_canvas.configure(yscrollcommand=lambda a, b: self._draw_thumb())
        self.itin_canvas.bind("<MouseWheel>", self._scroll_itin)
        self.itin_canvas.bind("<Configure>", lambda e: self._draw_itinerary())

    def _build_right(self):
        outer, right = self._panel(self)
        outer.grid(row=0, column=2, sticky="ns", padx=(14, 0))
        scroller = ScrollFrame(right, bg=T.PANEL, width=294)
        scroller.pack(fill="both", expand=True, padx=(14, 4), pady=12)
        self._inner = scroller.inner
        body = self._inner

        self.ticket = tk.Canvas(body, bg=T.PANEL, height=152, highlightthickness=0, bd=0)
        self.ticket.pack(fill="x")
        self.ticket.bind("<Configure>", lambda e: self._draw_ticket())

        grid = tk.Frame(body, bg=T.PANEL)
        grid.pack(fill="x", pady=(12, 0))
        self.metrics = {}
        for i, (key, title, color) in enumerate((("revenue", "RECEITA", T.GREEN),
                                                 ("costs", "CUSTOS", T.ORANGE),
                                                 ("profit", "LUCRO", T.AMBER2),
                                                 ("rate", "POR KM", T.CYAN))):
            cell = tk.Frame(grid, bg=T.mix(T.PANEL, "#ffffff", 0.03))
            cell.grid(row=i // 2, column=i % 2, sticky="nsew", padx=(0 if i % 2 == 0 else 4, 0),
                      pady=(0, 4))
            grid.grid_columnconfigure(i % 2, weight=1, uniform="m")
            tk.Label(cell, text=title, bg=cell.cget("bg"), fg=T.DIM, font=T.font(6.5, "bold")).pack(
                anchor="w", padx=9, pady=(7, 0))
            value = tk.Label(cell, text="—", bg=cell.cget("bg"), fg=color, font=T.font(12, "bold"))
            value.pack(anchor="w", padx=9)
            sub = tk.Label(cell, text="", bg=cell.cget("bg"), fg=T.MUTED, font=T.font(7), anchor="w")
            sub.pack(anchor="w", padx=9, pady=(0, 7))
            self.metrics[key] = (value, sub)

        self.bars = {}
        for key, title in (("load", "Ocupacao do reboque"), ("slack", "Folga sobre o prazo"),
                           ("diff", "Dificuldade")):
            row = tk.Frame(body, bg=T.PANEL)
            row.pack(fill="x", pady=(6, 0))
            self._label(row, title, 7.5, T.DIM).pack(side="left")
            val = self._label(row, "", 8, T.TXT, "bold")
            val.pack(side="right")
            bar = Bar(body, height=6, color=T.AMBER, bg=T.PANEL)
            bar.pack(fill="x", pady=(3, 0))
            self.bars[key] = (val, bar)

        head_w = tk.Frame(body, bg=T.PANEL)
        head_w.pack(fill="x", pady=(14, 0))
        self._label(head_w, "AVISOS", 7.5, T.DIM).pack(side="left")
        self.warn_count = self._label(head_w, "", 7.5, T.MUTED, "normal")
        self.warn_count.pack(side="right")
        self.warn_body = tk.Frame(body, bg=T.PANEL)
        self.warn_body.pack(fill="x", pady=(4, 0))

        self.ach = TruckAchievements(body, on_open=self._open_achievements, on_jump=self.jump_to,
                                     snapshot_provider=self.snapshot_provider)
        self.ach.pack(fill="x", pady=(14, 0))

        acts = tk.Frame(body, bg=T.PANEL)
        acts.pack(fill="x", pady=(14, 10))
        self.export_btn = RBtn(acts, text="Exportar trabalho (.txt)", command=self._export, height=34,
                               radius=9, fill=T.AMBER, hover=T.AMBER2, fg=T.ON_ACCENT,
                               font=T.font(9, "bold"))
        self.export_btn.pack(fill="x")
        self.copy_btn = RBtn(acts, text="Copiar resumo", command=self._copy_report, height=32,
                             radius=9, fill=T.mix(T.PANEL, "#ffffff", 0.04), hover=T.RAISE,
                             fg=T.MUTED, font=T.font(8.4, "bold"))
        self.copy_btn.pack(fill="x", pady=(6, 0))
        self.copy_mk_btn = RBtn(acts, text="Copiar marcadores do mapa", command=self._copy_markers,
                                height=32, radius=9, fill=T.mix(T.PANEL, "#ffffff", 0.04),
                                hover=T.RAISE, fg=T.MUTED, font=T.font(8.4, "bold"))
        self.copy_mk_btn.pack(fill="x", pady=(6, 0))
        self.deliver_btn = RBtn(acts, text="Marcar como entregue", command=self._deliver, height=32,
                                 radius=9, fill=T.mix(T.PANEL, T.GREEN, 0.18), hover=T.mix(T.PANEL, T.GREEN, 0.3),
                                 fg=T.GREEN, font=T.font(8.4, "bold"))
        self.deliver_btn.pack(fill="x", pady=(6, 0))
        self.career_lbl = self._label(body, "", 7.2, T.DIM, "normal", justify="left",
                                      wraplength=270, anchor="w")
        self.career_lbl.pack(fill="x", pady=(2, 10))
        self._refresh_career();

    # ---------------------------------------------------- legendas
    def _sync_combos(self):
        o = CITY_BY_ID.get(self.settings.get("truck_origin"))
        d = CITY_BY_ID.get(self.settings.get("truck_dest"))
        self.combo_origin.set(o["name"] if o else "—", (o["country"] if o else ""))
        self.combo_dest.set(d["name"] if d else "—", (d["country"] if d else ""))
        stops = self.settings.get("truck_stops") or []
        names = [CITY_BY_ID[s]["name"] for s in stops if s in CITY_BY_ID]
        text = ", ".join(names) if names else "Sem paragens"
        self.combo_stops.set(_clamp(text, 30), "%d paragem%s" % (len(names), "" if len(names) == 1 else "s")
                        if names else "direto")
        self.stops_lbl.configure(text=("%d" % len(names)) if names else "nenhuma")
        truck = self._truck()
        self.combo_truck.set(truck["name"], "%s cv" % fmt(truck["power"]))
        ed = self._edition()
        self.combo_truck.set(truck["name"], "%s · %s" % (fmt(truck["power"]), TK.EDITION_LABEL[ed])
                        if ed != "standard" else "%s cv" % fmt(truck["power"]))
        self._sync_edition()
        acc = self._accessories()
        self.combo_acc.set("Acessorios", "%d · %s" % (len(acc), eur(TK.accessories_for(acc)))
                           if acc else "nenhum")
        trailer = self._trailer()
        self.combo_trailer.set(trailer["name"], "%s t" % fmt(trailer["capacity"], 1))
        cargo = self._cargo()
        self.combo_cargo.set(_clamp(cargo["name"], 26), "%s t" % fmt(cargo["t"], 1))
        self.mass_lbl.configure(text="%s / %s t" % (fmt(self._mass(), 1), fmt(self._capacity(), 1)))

    def _sync_edition(self):
        for child in self.edition_host.winfo_children():
            child.destroy()
        eds = TK.editions_for(self._truck()["id"])
        if len(eds) < 2:
            return
        self._label(self.edition_host, "EDICAO (1.62)").pack(anchor="w", pady=(0, 3))
        seg = Segmented(self.edition_host, [(e, TK.EDITION_LABEL[e].replace("Edition ", "")) for e in eds],
                        value=self._edition(), command=self._on_edition, height=26, bg=T.PANEL)
        seg.pack(fill="x")

    def _sync_type(self):
        jt = self._type()
        note = TK.JOB_TYPE_NOTE.get(jt, "")
        self.type_note.configure(text=note)
        # pesadas e especiais nao encadeiam: o segmentado fica trancado
        self.seg_chain.set(self._chain())

        single_only = jt in ("heavy", "special")
        try:
            self.seg_chain.set_enabled(not single_only)
        except AttributeError:
            pass
        # trabalhos de empresa desaparecem para quem tem camiao proprio
        self.sw_own.set_enabled(TK.job_needs_own_trailer(jt))

    def _rebuild_mass(self):
        if self.mass_slider is not None:
            self.mass_slider.destroy()
            self.mass_slider = None
        cap = max(6.0, self._capacity())
        value = min(self._mass(), cap)
        self.mass_slider = Slider(self.mass_host, 4, cap, value, self._on_mass, height=30, bg=T.PANEL)
        self.mass_slider.pack(fill="x")
        self.mass_slider.bind("<ButtonRelease-1>", lambda e: self.generate(silent=True))
        self.mass_lbl.configure(text="%s / %s t" % (fmt(self._mass(), 1), fmt(cap, 1)))

    # ------------------------------------------------------------ acoes
    def _on_type(self, value):
        self.settings["truck_job_type"] = value
        if value in ("heavy", "special"):
            self.settings["truck_chain"] = "single"
            self.settings["truck_trailer"] = TK.trailer_for_job(value, self.settings.get("truck_trailer"))
        cargos = TK.cargos_for_job(value, self._trailer()["id"])
        if not any(c["name"] == self.settings.get("truck_cargo") for c in cargos):
            self.settings["truck_cargo"] = cargos[0]["name"]
            self.settings["truck_mass"] = cargos[0]["t"]
        self.save()
        self._sync_type()
        self._rebuild_mass()
        self._sync_combos()
        self.generate(silent=True)

    def _on_city(self, role, cid):
        other = "truck_dest" if role == "truck_origin" else "truck_origin"
        if self.settings.get(other) == cid:
            self.settings[other] = self.settings.get(role)
        self.settings[role] = cid
        self.settings["truck_stops"] = [s for s in (self.settings.get("truck_stops") or [])
                                        if s not in (self.settings.get("truck_origin"),
                                                     self.settings.get("truck_dest"))]
        self.save()
        self._sync_combos()
        self.generate(silent=True)

    def _swap(self):
        a, b = self.settings.get("truck_origin"), self.settings.get("truck_dest")
        self.settings["truck_origin"], self.settings["truck_dest"] = b, a
        self.save()
        self._sync_combos()
        self.generate(silent=True)

    def _pick_stops(self):
        origin = self.settings.get("truck_origin")
        dest = self.settings.get("truck_dest")
        busiest = sorted(cities_for_dlcs(tuple(self.settings.get("dlcs") or ["base"])),
                         key=lambda c: (-c["tier"], c["name"]))
        options = [{"key": c["id"], "name": c["name"], "sub": c["country"],
                    "meta": "%d★" % c["tier"]} for c in busiest
                   if c["id"] not in (origin, dest)]
        current = list(self.settings.get("truck_stops") or [])
        ChoiceDialog(self.winfo_toplevel(), "Paragens intermédias", options, current=current,
                     subtitle="Segura Ctrl para escolher varias; a ordem e escolhida pela rota.",
                     multi=True, on_apply=self._on_stops)

    def _on_stops(self, ids):
        owned = set(self._owned_ids())
        origin, dest = self.settings.get("truck_origin"), self.settings.get("truck_dest")
        clean = []
        for cid in ids or ():
            if cid in owned and cid not in (origin, dest) and cid not in clean:
                clean.append(cid)
        self.settings["truck_stops"] = clean[:6]
        self.save()
        self._sync_combos()
        self.generate(silent=True)

    def _pick_truck(self):
        options = [{"key": t["id"], "name": t["name"], "sub": t["desc"],
                    "meta": "%s cv · %s L/100" % (fmt(t["power"]), fmt(t["consumption"], 1))}
                   for t in TK.TRUCKS]
        ChoiceDialog(self.winfo_toplevel(), "Camiao", options, current=self._truck()["id"],
                     subtitle="O camiao muda a potencia, o consumo e o alcance do deposito",
                     on_pick=self._on_truck)

    def _on_truck(self, tid):
        self.settings["truck_model"] = tid
        self.settings["truck_edition"] = "standard"
        self.save()
        self._sync_combos()
        self.generate(silent=True)

    def _on_edition(self, value):
        self.settings["truck_edition"] = value
        self.save()
        self._sync_combos()
        self.generate(silent=True)

    def _pick_accessories(self):
        chosen = set(self._accessories())
        options = [{"key": a["id"], "name": a["name"], "sub": "Acessorio de concessionario",
                    "meta": eur(a["price"])} for a in TK.ACCESSORIES]
        def on_pick(key):
            chosen.discard(key) if key in chosen else chosen.add(key)
            self.settings["truck_acc"] = [a["id"] for a in TK.ACCESSORIES if a["id"] in chosen]
            self.save()
            self._sync_combos()
            self.generate(silent=True)
        ChoiceDialog(self.winfo_toplevel(), "Acessorios", options, current=self._accessories(),
                     subtitle="Clica para ligar ou desligar; o preco entra no custo do equipamento.",
                     multi=False, on_pick=None, on_apply=None) if False else None
        self._acc_dialog(options, chosen, on_pick)

    def _acc_dialog(self, options, chosen, on_pick):
        ChoiceDialog(self.winfo_toplevel(), "Acessorios",
                     [dict(o, meta="● " + o["meta"] if o["key"] in chosen else o["meta"])
                      for o in options], current=[o["key"] for o in options if o["key"] in chosen],
                     subtitle="Clica para ligar ou desligar; o preco entra nos custos.",
                     multi=True, on_apply=lambda ids: [on_pick(o["key"]) for o in options
                                                       if (o["key"] in ids) != (o["key"] in chosen)])

    def _pick_trailer(self):
        jt = self._type()
        pool = [t for t in TK.TRAILERS if TK.cargos_for_job(jt, t["id"])] or TK.TRAILERS
        options = [{"key": t["id"], "name": t["name"],
                    "sub": ", ".join(c["name"] for c in TK.cargos_for(t["id"])[:3]) + "…",
                    "meta": "%s t · %s" % (fmt(t["capacity"], 1), eur(t["price"]))}
                   for t in pool]
        ChoiceDialog(self.winfo_toplevel(), "Reboque", options, current=self._trailer()["id"],
                     subtitle="Preco de concessionario e capacidade maxima do reboque",
                     on_pick=self._on_trailer)

    def _on_trailer(self, tid):
        self.settings["truck_trailer"] = tid
        cargos = TK.cargos_for_job(self._type(), tid) or TK.cargos_for(tid)
        self.settings["truck_cargo"] = cargos[0]["name"]
        self.settings["truck_mass"] = min(cargos[0]["t"], TK.trailer(tid)["capacity"] *
                                           TK.CHAIN_CAPACITY.get(self._chain(), 1.0))
        self.save()
        self._rebuild_mass()
        self._sync_combos()
        self.generate(silent=True)

    def _cargo_sub(self, cargo):
        extra = [TK.CLASS_LABEL.get(cargo["cls"], ""), "ADR" if cargo.get("adr") else "",
                 "refrigerada" if cargo.get("temp") else "",
                 "pesada" if cargo.get("heavy") else "",
                 "sobredimensionada" if cargo.get("oversize") else ""]
        out = " · ".join(x for x in extra if x)
        if cargo.get("dim"):
            out += " · %s m" % cargo["dim"]
        return out

    def _pick_cargo(self):
        cargos = self._cargos()
        options = [{"key": c["name"], "name": c["name"], "sub": self._cargo_sub(c),
                    "meta": "%s t" % fmt(c["t"], 1)} for c in cargos]
        ChoiceDialog(self.winfo_toplevel(), "Carga", options, current=self._cargo()["name"],
                     subtitle="Cargas que o %s pode levar" % self._trailer()["name"],
                     on_pick=self._on_cargo)

    def _on_cargo(self, name):
        for cargo in self._cargos():
            if cargo["name"] == name:
                self.settings["truck_cargo"] = cargo["name"]
                self.settings["truck_mass"] = min(cargo["t"], self._capacity())
                if cargo.get("heavy") or cargo.get("special"):
                    tid = TK.trailer_for_job(self._type(), cargo.get("trailer"))
                    if tid:
                        self.settings["truck_trailer"] = tid
                break
        self.save()
        self._rebuild_mass()
        self._sync_combos()
        self.generate(silent=True)

    def _on_mass(self, value):
        try:
            mass = float(value)
        except (TypeError, ValueError):
            mass = self._cargo()["t"]
        if mass != mass or mass in (float("inf"), float("-inf")):   # NaN/inf
            mass = self._cargo()["t"]
        # nunca abaixo da tara do camiao nem acima da capacidade do conjunto
        cap = float(self._capacity())
        mass = max(min(mass, cap), min(cap, 0.0))
        self.settings["truck_mass"] = round(mass, 1)
        self.mass_lbl.configure(text="%s / %s t" % (fmt(self._mass(), 1), fmt(self._capacity(), 1)))

    def _on_chain(self, value):
        self.settings["truck_chain"] = value
        self.save()
        self._rebuild_mass()
        self.generate(silent=True)

    def _on_style(self, value):
        self.settings["truck_style"] = value
        self.save()
        self.generate(silent=True)

    def _on_urgent(self, value):
        self.settings["truck_urgent"] = bool(value)
        self.save()
        self.generate(silent=True)

    def _on_own(self, value):
        self.settings["truck_own"] = bool(value)
        self.save()
        self.generate(silent=True)

    def _normalize_depart(self, _event=None):
        text = self.entry_depart.get().strip().replace(".", ":").replace("h", ":")
        parts = [p for p in text.split(":") if p != ""]
        try:
            hh, mm = int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
            hh, mm = max(0, min(23, hh)), max(0, min(59, mm))
        except (ValueError, IndexError):
            hh, mm = 8, 0
        text = "%02d:%02d" % (hh, mm)
        self.entry_depart.delete(0, "end")
        self.entry_depart.insert(0, text)
        if self.settings.get("truck_depart") != text:
            self.settings["truck_depart"] = text
            self.save()
            self.generate(silent=True)

    # -------------------------------------------------------- gerar
    def _plan_kwargs(self):
        return dict(
            truck_id=self._truck()["id"],
            trailer_id=self._trailer()["id"],
            cargo_name=self._cargo()["name"],
            mass_t=self._mass(),
            dlcs=tuple(self.settings.get("dlcs") or ["base"]),
            style=self.settings.get("truck_style", "rapida"),
            depart=self.settings.get("truck_depart", "08:00"),
            urgent=bool(self.settings.get("truck_urgent")),
            chain=self._chain(),
            own_trailer=bool(self.settings.get("truck_own", True)),
            job_type=self._type(),
            stops=list(self.settings.get("truck_stops") or []),
            edition=self._edition(),
            accessories=self._accessories(),
            career=self.career,
        )

    def generate(self, silent=False):
        """Reconstroi o trabalho com os campos atuais (nunca levanta)."""
        try:
            job = plan_job(self.settings.get("truck_origin"), self.settings.get("truck_dest"),
                           **self._plan_kwargs())
        except (ValueError, KeyError) as exc:
            if not silent:
                self.toast(str(exc), "err")
            return
        self.job = job
        self.settings["truck_mass"] = job["mass_t"]
        self.render()
        if not silent:
            dia = (" dia %d" % job["deadline_day"]) if job["deadline_day"] > 1 else ""
            self.toast("Trabalho %s · %s km · prazo%s %s" % (job["id"], fmt(job["total_km"]), dia,
                                                          job["deadline"]), "ok")

    def _adopt(self, job):
        """Passa um trabalho sorteado para o formulario."""
        self.settings["truck_job_type"] = job["job_type"]
        self.settings["truck_origin"] = job["origin"]["id"]
        self.settings["truck_dest"] = job["destination"]["id"]
        self.settings["truck_trailer"] = job["trailer"]["id"]
        self.settings["truck_cargo"] = job["cargo"]["name"]
        self.settings["truck_mass"] = job["mass_t"]
        self.settings["truck_chain"] = job["chain"]
        self.settings["truck_urgent"] = job["urgent"]
        self.settings["truck_own"] = job["own_trailer"]
        self.settings["truck_style"] = job["style"]
        self.settings["truck_depart"] = job["depart"]
        self.settings["truck_stops"] = list(job.get("stops") or [])
        self.seg_type.set(job["job_type"])
        self.seg_chain.set(job["chain"])
        self.seg_style.set(job["style"])
        self.sw_urgent.set(job["urgent"])
        self.sw_own.set(job["own_trailer"])
        self.entry_depart.delete(0, "end")
        self.entry_depart.insert(0, job["depart"])
        self.save()
        self._sync_type()
        self._rebuild_mass()
        self._sync_combos()
        self.job = job
        self.render()

    def _random(self):
        try:
            job = random_job(dlcs=tuple(self.settings.get("dlcs") or ["base"]),
                             style=self.settings.get("truck_style", "rapida"),
                             truck_id=self._truck()["id"],
                             depart=self.settings.get("truck_depart", "08:00"),
                             urgent=bool(self.settings.get("truck_urgent")),
                             chain=self._chain(),
                             own_trailer=bool(self.settings.get("truck_own", True)),
                             job_type=self._type())
        except ValueError as exc:
            self.toast(str(exc), "err")
            return
        self._adopt(job)
        self.toast("%s · %s km · %s de lucro" % (job["title"], fmt(job["total_km"]), eur(job["profit"])), "ok")

    def _offers(self):
        """Tres propostas sorteadas do tipo actual: escolhe-se a melhor proposta."""
        jt = self._type()
        cands = []
        for i in range(3):
            try:
                cands.append(random_job(dlcs=tuple(self.settings.get("dlcs") or ["base"]),
                                        style=self.settings.get("truck_style", "rapida"),
                                        truck_id=self._truck()["id"],
                                        depart=self.settings.get("truck_depart", "08:00"),
                                        urgent=bool(self.settings.get("truck_urgent")),
                                        chain=self._chain(),
                                        own_trailer=bool(self.settings.get("truck_own", True)),
                                        job_type=jt, seed=int(time.time() * 1000) % 100000 + i * 7))
            except ValueError as exc:
                self.toast(str(exc), "err")
                return
        if not cands:
            return
        best = best_of(cands)
        options = []
        for job in cands:
            options.append({"key": job["id"], "name": "%s · %s" % (job["title"], eur(job["profit"])),
                            "sub": "%s -> %s · %s t · %s" % (job["shipper"], job["receiver"],
                                                             fmt(job["mass_t"], 1), job["cargo"]["name"]),
                            "meta": ("MELHOR · " if job is best else "") +
                                    "%s/km" % ("€" + fmt(job["profit_per_km"], 2))})
        ChoiceDialog(self.winfo_toplevel(), "Propostas do mercado", options,
                     subtitle="Ordenadas pela proposta; clica para a aceitar no formulario.",
                     on_pick=lambda kid: self._adopt(next(j for j in cands if j["id"] == kid)))

    # ------------------------------------------------------ render
    def render(self):
        job = self.job
        if not job or not self.alive():
            return
        self.map.set_route(job, [])
        self.map_title.configure(text=job["title"])
        self.map_sub.configure(text="%s · %s · %s (%s t)" % (
            job["job_label"], job["truck"]["name"], job["trailer"]["name"], fmt(job["mass_t"], 1)))
        self.map_badge.set_text("%s km" % fmt(job["total_km"]))
        self.map_badge.set_text("%s km" % fmt(job["total_km"]))
        self.itin_sub.configure(text="%d dia%s · %s ao volante" % (
            job["days"], "s" if job["days"] > 1 else "", job["drive_human"]))
        self._draw_ticket()
        self._draw_itinerary()
        extra = " · %s" % eur(job["company_bonus"]) if job.get("company_bonus") else ""
        self.metrics["revenue"][0].configure(text=eur(job["revenue"]))
        self.metrics["revenue"][1].configure(text="%s EUR/km · %s%s" % (fmt(job["rate_km"], 2),
                                                               job["shipper"], extra))
        self.metrics["costs"][0].configure(text=eur(job["costs_total"]))
        top = sorted(job["costs"].items(), key=lambda kv: -kv[1])[:1]
        self.metrics["costs"][1].configure(text=("%s %s" % (top[0][0], eur(top[0][1]))) if top else "sem custos")
        self.metrics["profit"][0].configure(text=eur(job["profit"]))
        self.metrics["profit"][1].configure(text="margem %s%%" % fmt(100 * job["profit"] /
                                                              max(job["revenue"], 1), 0))
        self.metrics["rate"][0].configure(text="€" + fmt(job["profit_per_km"], 2))
        self.metrics["rate"][1].configure(text="%s XP" % fmt(job["xp"]))
        self.bars["load"][0].configure(text="%s%%" % fmt(job["load"] * 100, 0))
        self.bars["load"][1].set(job["load"])
        self.bars["slack"][0].configure(text="%sh%02d" % (fmt(job["slack"] // 60), job["slack"] % 60))
        self.bars["slack"][1].set(min(1.0, job["slack"] / 480.0))
        self.bars["diff"][0].configure(text="%d/100" % job["difficulty"])
        self.bars["diff"][1].set(job["difficulty"] / 100.0)
        self._render_warnings(job)
        self._render_achievements(job)

    def _render_warnings(self, job):
        for child in self.warn_body.winfo_children():
            child.destroy()
        self.warn_count.configure(text="%d" % len(job["warnings"]) if job["warnings"] else "0")
        if not job["warnings"]:
            self._label(self.warn_body, "Sem avisos: carga legal e prazo folgado.", 8, T.GREEN, "normal",
                        wraplength=250, justify="left").pack(anchor="w", pady=(2, 0))
            return
        colors = {"bad": T.RED, "warn": T.ORANGE, "info": T.CYAN}
        for level, text in job["warnings"]:
            row = tk.Frame(self.warn_body, bg=T.PANEL)
            row.pack(fill="x", pady=(2, 2))
            dot = tk.Label(row, text="●", bg=T.PANEL, fg=colors.get(level, T.MUTED), font=T.font(6))
            dot.pack(side="left", padx=(0, 6), anchor="n", pady=(2, 0))
            lbl = tk.Label(row, text=text, bg=T.PANEL, fg=T.MUTED, font=T.font(7.8),
                           justify="left", anchor="w", wraplength=236)
            lbl.pack(side="left", fill="x", expand=True)

    def _render_achievements(self, job=None):
        job = job or self.job
        if not job or not hasattr(self, "ach") or not self.alive():
            return
        snap = None
        try:
            snap = self.snapshot_provider() if self.snapshot_provider else None
        except Exception:
            snap = None
        plan = None if snap is not None else catalog_plan_rows()
        self.ach.set(job["hits"], snapshot=snap, plan=plan)

    def _draw_ticket(self):
        c = self.ticket
        c.delete("all")
        w = c.winfo_width() or 272
        h = 152
        T.round_rect(c, 0, 0, w - 2, h, 14, fill=T.mix(T.PANEL, T.AMBER, 0.15),
                     outline=T.mix(T.PANEL, T.AMBER, 0.3))
        job = self.job
        c.create_text(14, 15, text="TRABALHO", anchor="w", fill=T.mix(T.AMBER2, T.PANEL, 0.25),
                      font=T.font(7, "bold"))
        c.create_text(14, 31, text=(job["id"] if job else "—"), anchor="w", fill=T.TXT,
                      font=T.mono_font(12, "bold"))
        c.create_text(w - 14, 31, text=((("%d dia" % job["days"]) + ("s" if job["days"] > 1 else "") +
                                          " · " + job["chain_label"]) if job else ""), anchor="e",
                      fill=T.mix(T.AMBER2, T.PANEL, 0.35), font=T.font(7.5, "bold"))
        if not job:
            c.create_text(w / 2, h / 2 + 20, text="Sem trabalho ativo", fill=T.DIM, font=T.font(9))
            return
        c.create_line(14, 42, w - 14, 42, fill=T.mix(T.PANEL, T.AMBER, 0.22))
        c.create_text(14, 54, text=_clamp(job["shipper"], 18), anchor="w", fill=T.TXT, font=T.font(8.8, "bold"))
        c.create_text(14, 66, text="expedidor", anchor="w", fill=T.DIM, font=T.font(6.5))
        c.create_text(w - 14, 54, text=_clamp(job["receiver"], 18), anchor="e", fill=T.TXT,
                      font=T.font(8.8, "bold"))
        c.create_text(w - 14, 66, text="destinatario", anchor="e", fill=T.DIM, font=T.font(6.5))
        c.create_text(14, 88, text=job["origin"]["name"], anchor="w", fill=T.TXT, font=T.font(11, "bold"))
        c.create_text(14, 102, text=job["origin"]["country"], anchor="w", fill=T.DIM, font=T.font(7))
        c.create_text(w - 14, 88, text=job["destination"]["name"], anchor="e", fill=T.TXT,
                      font=T.font(11, "bold"))
        c.create_text(w - 14, 102, text=job["destination"]["country"], anchor="e", fill=T.DIM, font=T.font(7))
        mid = w / 2
        c.create_line(mid - 26, 92, mid + 18, 92, fill=T.mix(T.PANEL, T.AMBER2, 0.5), dash=(3, 4))
        c.create_line(mid + 20, 88, mid + 25, 92, mid + 20, 96, fill=T.mix(T.PANEL, T.AMBER2, 0.7))
        chegada = "CHEGADA" + ("·D%d" % job["arrive_day"] if job["arrive_day"] > 1 else "")
        prazo = "PRAZO" + ("·D%d" % job["deadline_day"] if job["deadline_day"] > 1 else "")
        cols = (("PARTIDA", job["depart"]), (chegada, job["arrive"]),
                (prazo, job["deadline"]), ("DISTÂNCIA", "%s km" % fmt(job["total_km"])))
        cw = (w - 24) / 4
        for i, (k, v) in enumerate(cols):
            x = 14 + i * cw
            c.create_text(x, 124, text=k, anchor="w", fill=T.mix(T.DIM, T.AMBER, 0.25), font=T.font(6.3, "bold"))
            c.create_text(x, 139, text=v, anchor="w", fill=T.TXT, font=T.mono_font(8.2, "bold"))

    def _draw_itinerary(self):
        if not hasattr(self, "itin_canvas") or not self.alive():
            return
        c = self.itin_canvas
        c.delete("all")
        if not self.job:
            c.create_text(200, 40, text="Gera um trabalho para ver a viagem", fill=T.DIM, font=T.font(9))
            return
        w = max(200, c.winfo_width())
        y = 6
        pts = self.job["points"]
        cx = 64
        for i, p in enumerate(pts):
            row_h = 46 if (p["rest"] or p["fuel"] or p.get("stop") or p["kind"] != "via") else 40
            if i < len(pts) - 1:
                c.create_line(cx, y + 22, cx, y + row_h + 22, fill=T.LINE2, width=1)
            c.create_text(10, y + 13, text=p["arrive"], anchor="w", fill=T.TXT, font=T.mono_font(9, "bold"))
            if p["dwell"]:
                c.create_text(10, y + 27, text=p["depart"], anchor="w", fill=T.DIM, font=T.mono_font(7.5))
            color = T.GREEN if p["kind"] == "origin" else T.ORANGE if p["kind"] == "dest" else T.AMBER
            r = 5.5 if p["kind"] != "via" else 3.5
            c.create_oval(cx - r, y + 16 - r, cx + r, y + 16 + r, fill=color, outline=T.PANEL, width=2)
            label = p["name"] + ("  · dia %d" % p["day"] if p["day"] > 1 else "")
            c.create_text(80, y + 10, text=label, anchor="w", fill=T.TXT, font=T.font(9.5, "bold"))
            sub = "%s km · %s" % (fmt(p["km"]), p["country"])
            if p.get("stop"):
                sub += " · paragem"
            c.create_text(80, y + 26, text=sub, anchor="w", fill=T.DIM, font=T.font(7.5))
            tx = w - 10
            labels = []
            if p["rest"]:
                labels.append(("pausa", T.CYAN))
            if p["fuel"]:
                labels.append(("abastece", T.AMBER2))
            if p.get("stop"):
                labels.append(("paragem", T.AMBER2))
            if i == 0:
                labels.append(("carrega", T.GREEN))
            elif i == len(pts) - 1:
                labels.append(("descarga", T.ORANGE))
            for text, col in reversed(labels[-2:]):
                tw = T.measure(T.font(7.5, "bold"), text) + 12
                T.round_rect(c, tx - tw, y + 9, tx, y + 25, 6, fill=T.mix(T.PANEL, col, 0.16), outline="")
                c.create_text(tx - tw / 2, y + 17, text=text, fill=col, font=T.font(7.5, "bold"))
                tx -= tw + 5
            y += row_h
        c.configure(scrollregion=(0, 0, w, y + 8))
        self._draw_thumb()

    def _draw_thumb(self):
        try:
            first, last = self.itin_canvas.yview()
            h = self.itin_bar.winfo_height() or 200
            self.itin_bar.coords(self.itin_thumb, 1, first * h, 6, max(last * h, first * h + 20))
        except Exception:
            pass

    def _scroll_itin(self, event):
        if not self.alive():
            return
        self.itin_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        self._draw_thumb()

    # --------------------------------------------------- carreira
    def _refresh_career(self):
        if not hasattr(self, "career_lbl") or not self.alive():
            return
        if self.career is None:
            self.career_lbl.configure(text="")
            return
        s = self.career.summary()
        self.career_lbl.configure(text="Carreira na app: %d trabalho%s · %s km · %s companhias · %s" % (
            s["jobs"], "" if s["jobs"] == 1 else "s", fmt(s["km"]), s["companies"],
            "serie de %d entregas" % s["streak"] if s["streak"] else "sem serie ativa"))

    def _deliver(self):
        if not self.job:
            self.toast("Gera um trabalho primeiro.", "err")
            return
        if self.career is None:
            self.toast("Carreira indisponivel nesta sessao.", "err")
            return
        news = self.career.record(self.job)
        bits = []
        if news.get("company"):
            bits.append("companhia nova: %s (+%s)" % (self.job["shipper"], eur(news.get("bonus") or 0)))
        if news.get("cargo"):
            bits.append("carga nova")
        if news.get("trailer"):
            bits.append("reboque novo")
        msg = "Entregue %s" % self.job["id"] + (" · " + ", ".join(bits) if bits else "")
        self.toast(msg, "ok")
        self._refresh_career()
        self.generate(silent=True)

    # ----------------------------------------------------- conquistas
    def jump_to(self, row):
        """Configura o mercado para a conquista escolhida e gera."""
        hint = job_plan_hint(row)
        jt = hint.get("job_type", "freight")
        owned = self._owned_ids()
        if hint.get("origin") in owned:
            self.settings["truck_origin"] = hint["origin"]
            if self.settings.get("truck_dest") == hint["origin"]:

                self.settings["truck_dest"] = next(c for c in owned if c != hint["origin"])
        self.settings["truck_job_type"] = jt
        self.settings["truck_stops"] = []
        if jt == "special":
            self.settings["truck_chain"] = "single"
            self.settings["truck_trailer"] = "special_low"
        self.save()
        # o sorteio garante uma carga do pacote certo, mesmo com o campo antigo
        try:
            job = random_job(dlcs=tuple(self.settings.get("dlcs") or ["base"]),
                             style=self.settings.get("truck_style", "rapida"),
                             truck_id=self._truck()["id"],
                             depart=self.settings.get("truck_depart", "08:00"),
                             urgent=bool(self.settings.get("truck_urgent")),
                             chain=self._chain(),
                             own_trailer=bool(self.settings.get("truck_own", True)),
                             job_type=jt)
        except ValueError as exc:
            self.toast(str(exc), "err")
            return
        self._adopt(job)
        self.toast("%s · %s" % (row.get("name", "Trabalho"), job["title"]), "ok")

    def _open_achievements(self):
        if callable(self.on_achievements):
            self.on_achievements()

    # ------------------------------------------------------- exportar
    def _export(self):
        job = self.job
        if not job:
            self.toast("Gera um trabalho antes de exportar.", "err")
            return
        try:
            os.makedirs(self.export_dir, exist_ok=True)
            path = os.path.join(self.export_dir, "carga_%s.txt" % job["id"])
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self._report(job))
        except OSError as exc:
            self.toast("Não consegui escrever o ficheiro: %s" % exc, "err")
            return
        self.toast("Trabalho exportado para %s" % os.path.basename(path), "ok")

    def _report(self, job):
        L = []
        L.append("BUSROUTE STUDIO - TRABALHO DE CARGA %s" % job["id"])
        L.append("=" * 62)
        L.append("%s -> %s" % (job["points"][0]["name"], job["points"][-1]["name"]))
        L.append("Tipo: %s   Camiao: %s   Reboque: %s   Carga: %s (%s t)"
                 % (job["job_label"], job["truck"]["name"], job["trailer"]["name"], job["cargo"]["name"],
                    fmt(job["mass_t"], 1)))
        if job.get("edition") not in (None, "standard"):
            L.append("Edicao: %s   Acessorios: %s" % (job["edition_label"],
                                                    ", ".join(job.get("accessories") or []) or "nenhum"))
        L.append("Expedidor: %s   Destinatario: %s" % (job["shipper"], job["receiver"]))
        L.append("Combinacao: %s   Perfil: %s   Partida: %s"
                 % (job["chain_label"], STYLE_LABEL.get(job["style"], job["style"]), job["depart"]))
        L.append("Distancia: %s km   Conducao: %s   %d dia(s)"
                 % (fmt(job["total_km"]), job["drive_human"], job["days"]))
        L.append("Chegada prevista: %s   Prazo: %s (%s)"
                 % (job["arrive"], job["deadline"], _fmt_slack(job["slack"])))
        L.append("Receita %s   Custos %s   Lucro %s   XP %s"
                 % (eur(job["revenue"]), eur(job["costs_total"]), eur(job["profit"]), fmt(job["xp"])))
        for key, value in sorted(job["costs"].items(), key=lambda kv: -kv[1]):
            L.append("   %-12s %s" % (COST_LABEL.get(key, key), eur(value)))
        L.append("")
        L.append("%-6s%-22s%9s  %s" % ("HORA", "CIDADE", "KM", "NOTAS"))
        for p in job["points"]:
            extra = []
            if p.get("stop"):
                extra.append("paragem")
            if p["rest"]:
                extra.append("pausa")
            if p["fuel"]:
                extra.append("abastece")
            L.append("  dia %d  %-6s%-22s%7s km  %s"
                     % (p["day"], p["arrive"], p["name"], fmt(p["km"]), " ".join(extra)))
        if job["warnings"]:
            L.append("")
            L.append("AVISOS")
            for _level, text in job["warnings"]:
                L.append("  - " + text)
        if job["hits"]:
            L.append("")
            L.append("CONQUISTAS QUE ESTE TRABALHO AJUDA")
            for hit in job["hits"]:
                meta = ACH.BY_KEY.get(hit["key"])
                L.append("  - %s: %s" % (meta["n"] if meta else hit["key"], hit["reason"]))
        L.append("")
        L.append("Valores de custo e prazo sao estimativas do gerador; o jogo nao cobra")
        L.append("portagens nem valida as horas de descanso.")
        return "\n".join(L) + "\n"

    def markers_report(self, job=None):
        """Marcadores do mapa (lat, lon, nome) para colar no Trucky ou no Google Maps."""
        job = job or self.job
        if not job:
            return ""
        L = []
        for p in job["points"]:
            L.append("%.5f,%.5f\t%s\t%s" % (p["lat"], p["lon"], p["name"], p["kind"]))
        return "\n".join(L)

    def _copy(self, text, ok_msg):
        try:
            self.winfo_toplevel().clipboard_clear()
            self.winfo_toplevel().clipboard_append(text)
            self.winfo_toplevel().update_idletasks()
        except tk.TclError as exc:
            self.toast("Não foi possível copiar: %s" % exc, "err")
            return
        Toast(self.winfo_toplevel(), ok_msg, "ok")

    def _copy_report(self):
        if not self.job:
            self.toast("Gera um trabalho primeiro.", "err")
            return
        self._copy(self._report(self.job), "Relatório do trabalho copiado")

    def _copy_markers(self):
        if not self.job:
            self.toast("Gera um trabalho primeiro.", "err")
            return
        self._copy(self.markers_report(), "Marcadores (lat, lon) copiados")


def _fmt_slack(minutes):
    minutes = int(minutes or 0)
    if minutes < 0:
        return "%sh%02d de atraso" % (-minutes // 60, -minutes % 60)
    return "%sh%02d de folga" % (minutes // 60, minutes % 60)
            
