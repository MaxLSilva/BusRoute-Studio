"""Seletor de cidades em mapa interativo (arrastar + zoom + clique)."""
from __future__ import annotations

import tkinter as tk

from . import theme as T
from . import winutil
from .basemap import BG as MAP_BG, BaseMap
from .widgets import RBtn


class MapPicker(tk.Toplevel):
    """Mapa arrastavel com as cidades disponiveis.

    Modo simples: clicar numa cidade devolve-a por on_pick (a interface atualiza
    por tras) e o botao "Usar cidade" fecha.
    Modo multi: clicar marca/desmarca paragens (numeradas pela ordem de escolha)
    e o botao Aplicar devolve a lista por on_apply.
    """

    def __init__(self, master, cities, current=None, on_pick=None, title="Escolher cidade",
                 highlight=(), multi=False, on_apply=None, apply_label="Aplicar paragens",
                 subtitle=None):
        super().__init__(master)
        self.on_pick = on_pick
        self.on_apply = on_apply
        self.multi = multi
        self.cities = list(cities)
        self.current = current
        self._order = [c for c in highlight]
        self.selected = current
        self.apply_label = apply_label
        # a janela usa os tokens do tema: o BG da Basemap e o fundo do mapa
        # (escuro em todos os temas) e nao pode pintar a caixa toda
        self.configure(bg=T.BG)
        self.transient(master)
        w, h = 980, 660
        sw, sh = master.winfo_screenwidth(), master.winfo_screenheight()
        x = master.winfo_rootx() + max(10, (master.winfo_width() - w) // 2)
        y = master.winfo_rooty() + max(10, (master.winfo_height() - h) // 2)
        self.geometry(f"{min(w, sw - 40)}x{min(h, sh - 90)}+{max(4, x)}+{max(4, y)}")
        self.minsize(660, 470)
        self.title(title)

        head = tk.Frame(self, bg=T.BG)
        head.pack(fill="x", padx=22, pady=(16, 4))
        tk.Label(head, text=title, bg=T.BG, fg=T.TXT, font=T.font(15, "bold")).pack(anchor="w")
        hint = subtitle or ("Clique nas cidades para marcar ou desmarcar paragens - a rota passa por elas "
                            "pela ordem numerada" if multi else
                            "Arraste para mover - roda do rato para zoom - clique numa cidade")
        tk.Label(head, text=hint, bg=T.BG, fg=T.MUTED, font=T.font(8.5)).pack(anchor="w", pady=(3, 0))

        search = tk.Frame(self, bg=T.PANEL2, highlightthickness=1, highlightbackground=T.LINE)
        search.pack(fill="x", padx=22, pady=(10, 12))
        self.entry = tk.Entry(search, bg=T.PANEL2, fg=T.TXT, insertbackground=T.TXT, relief="flat",
                              font=T.font(10), highlightthickness=0)
        self.entry.pack(side="left", fill="x", expand=True, ipady=7, padx=10)
        self.entry.bind("<KeyRelease>", lambda e: self._filter(self.entry.get()))
        self._ph = tk.Label(search, text="Procurar cidade...", bg=T.PANEL2, fg=T.DIM, font=T.font(10))
        self._ph.place(in_=self.entry, x=10, rely=0.5, anchor="w")
        self.entry.bind("<FocusIn>", lambda e: self._ph.place_forget())
        self.entry.bind("<FocusOut>", lambda e: self._ph.place(in_=self.entry, x=10, rely=0.5, anchor="w")
                        if not self.entry.get() else None)
        self.hint = tk.Label(search, text="", bg=T.PANEL2, fg=T.DIM, font=T.font(8))
        self.hint.pack(side="right", padx=10)

        holder = tk.Frame(self, bg=T.LINE)
        holder.pack(fill="both", expand=True, padx=22)
        # o mapa mantem a paleta propria (MAP_BG); a moldura e que segue o tema
        self.map = BaseMap(holder, cities=self.cities, bg=MAP_BG, on_city=self._click_city)
        self.map.pack(fill="both", expand=True, padx=1, pady=1)
        self.map.on_view_change = self._update_foot
        self.map.set_current(current)
        self.map.set_selected(current)
        self.map.set_highlight(self._order, numbered=True)

        foot = tk.Frame(self, bg=T.BG)
        foot.pack(fill="x", padx=22, pady=(10, 16))
        self.foot_left = tk.Label(foot, text="", bg=T.BG, fg=T.MUTED, font=T.font(8.5, "bold"))
        self.foot_left.pack(side="left")
        self.btn_apply = RBtn(foot, text=apply_label if multi else "Usar esta cidade",
                              command=self._apply, height=34, radius=10,
                              fill=T.AMBER, hover=T.AMBER2, fg=T.ON_ACCENT, font=T.font(9.5, "bold"),
                              padx=18, bg=T.BG)
        self.btn_apply.pack(side="right")
        self.btn_zin = RBtn(foot, text="+", command=lambda: self.map.zoom_by(1.35), width=40, height=34,
                            radius=10, fill=T.RAISE, hover=T.LINE2, fg=T.MUTED,
                            font=T.font(12, "bold"), padx=0, bg=T.BG)
        self.btn_zin.pack(side="right", padx=(6, 0))
        self.btn_zout = RBtn(foot, text="-", command=lambda: self.map.zoom_by(1 / 1.35), width=40, height=34,
                             radius=10, fill=T.RAISE, hover=T.LINE2, fg=T.MUTED,
                             font=T.font(12, "bold"), padx=0, bg=T.BG)
        self.btn_zout.pack(side="right", padx=(6, 0))
        self.zoom_lbl = tk.Label(foot, text="", bg=T.BG, fg=T.DIM, font=T.font(8))
        self.zoom_lbl.pack(side="right", padx=(0, 10))

        self.bind("<Return>", lambda e: self._apply())
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(60, self._start)

    def _start(self):
        if T.DARK:
            winutil.dark_title(self)
        self.map.fit()
        self.entry.focus_set()
        self._update_foot()

    def _update_foot(self):
        if self.multi:
            n = len(self._order)
            self.foot_left.configure(text=f"{n} paragem(ns) escolhidas - a rota passa por elas pela ordem",
                                     fg=T.CYAN if n else T.MUTED)
        else:
            self.foot_left.configure(text="Clique numa cidade para a escolher", fg=T.MUTED)
        width_deg = (self.map.winfo_width() or 800) / max(0.01, self.map._ppd)
        self.zoom_lbl.configure(text=f"vista {width_deg:.0f} graus")

    # ------------------------------------------------------------ eventos
    def _click_city(self, city):
        if self.multi:
            self._toggle(city["id"])
        else:
            self._pick(city["id"])

    def _filter(self, query):
        n = self.map.set_filter(query)
        self.hint.configure(text=f"{n} cidades" if (query or "").strip() else "",
                            fg=T.AMBER2 if (query or "").strip() else T.DIM)
        if (query or "").strip() and n:
            self.selected = self.map._filtered[0]["id"]
            self.map.set_selected(self.selected)
            self.map._draw()

    def _pick(self, cid):
        self.selected = cid
        self.map.set_selected(cid)
        self.map._draw()
        if self.on_pick:
            self.on_pick(cid)

    def _toggle(self, cid):
        if cid in self._order:
            self._order.remove(cid)
        else:
            self._order.append(cid)
        self.map.set_highlight(self._order, numbered=True)
        self.map._draw()
        self._update_foot()

    def _apply(self):
        if self.multi:
            if self.on_apply:
                self.on_apply(list(self._order))
        elif self.selected:
            if self.on_pick:
                self.on_pick(self.selected)
        self.destroy()
