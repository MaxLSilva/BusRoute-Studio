"""Vista de conquistas: o que já tens, o que falta e que rota fazer a seguir."""
from __future__ import annotations

import datetime
import tkinter as tk

from busroute import achievements as A

from . import theme as T
from .widgets import RBtn, Segmented

SOURCE_LABEL = {
    "steam": "Steam",
    "save": "Save do jogo",
    "sem dados": "a confirmar",
    "desconhecido": "Sem dados",
}

FILTERS = (("todas", "Todas"), ("faltam", "Faltam"), ("feitas", "Concluídas"), ("quase", "Quase lá"))

CARD_H = 62
GAP = 6
COL_W = 292


def _plural(n, one, many):
    return "%d %s" % (n, one if n == 1 else many)


def _fmt_date(ts):
    if not ts:
        return ""
    try:
        d = datetime.datetime.fromtimestamp(ts)
    except (OverflowError, OSError, ValueError):
        return ""
    return d.strftime("%d/%m/%Y")


class AchievementCard(tk.Canvas):
    """Linha de conquista desenhada num canvas (agradável e barata de repintar)."""

    def __init__(self, master, row, on_plan, on_hover):
        super().__init__(master, bg=T.PANEL, highlightthickness=0, bd=0, height=CARD_H)
        self.row = row
        self.on_plan = on_plan
        self.on_hover = on_hover
        self.hover = False
        self._plan_hot = False
        self._tamanho = (0, 0)
        # So redesenha quando o tamanho muda de facto. Sem esta guarda, cada
        # ajuste da grelha redesenhava todos os cartoes e bloqueava a lista.
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<Motion>", self._motion)
        self.bind("<Button-1>", self._click)
        self.configure(cursor="hand2")

    def _on_configure(self, e):
        tamanho = (e.width, e.height)
        if tamanho == self._tamanho:
            return
        self._tamanho = tamanho
        self.redraw()

    def _enter(self, _e):
        self.hover = True
        self.redraw()
        self.on_hover(self.row)

    def _leave(self, _e):
        self.hover = False
        self._plan_hot = False
        self.redraw()

    def _plan_box(self, w):
        return (w - 92, (CARD_H - 24) / 2, w - 10, (CARD_H + 24) / 2)

    def _motion(self, e):
        w = self.winfo_width()
        x1, y1, x2, y2 = self._plan_box(w)
        hot = x1 <= e.x <= x2 and y1 <= e.y <= y2
        if hot != self._plan_hot:
            self._plan_hot = hot
            self.redraw()

    def _click(self, e):
        w = self.winfo_width()
        x1, y1, x2, y2 = self._plan_box(w)
        if x1 <= e.x <= x2 and y1 <= e.y <= y2:
            self.on_plan(self.row)

    def redraw(self):
        # o mesmo conteudo ao mesmo tamanho: os itens ja estao certos
        r = self.row or {}
        sig = (self.winfo_width(), self.winfo_height(), self.hover, self._plan_hot, r.get("key"),
               r.get("done"), r.get("ratio"), r.get("current"), r.get("unlocked_at"))
        if sig == getattr(self, "_sig", None):
            return
        self._sig = sig
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height() or CARD_H
        if w < 40:
            return
        r = self.row
        done = r["done"]
        ratio = r["ratio"]
        base = T.PANEL2 if self.hover else T.PANEL
        accent = T.GREEN if done else (T.AMBER if ratio > 0 else T.DIM)
        T.round_rect(self, 1, 2, w - 1, h - 2, 10, fill=base, outline=T.LINE2 if self.hover else T.LINE)
        T.round_rect(self, 1, 8, 4, h - 8, 2, fill=accent, outline="")
        cx, cy, rad = 30, h / 2, 13
        self.create_oval(cx - rad, cy - rad, cx + rad, cy + rad, outline=T.mix(base, "#ffffff", 0.07), width=3)
        if ratio > 0.001:
            self.create_arc(cx - rad, cy - rad, cx + rad, cy + rad, start=90, extent=-359.9 * min(1, ratio),
                            style="arc", outline=accent, width=3)
        if done:
            self.create_text(cx, cy + 0.5, text="✓", fill=T.GREEN, font=T.font(11, "bold"))
        elif r["max"] > 1:
            self.create_text(cx, cy + 0.5, text=str(r["current"]), fill=T.TXT, font=T.mono_font(8.5, "bold"))
        tx = 54
        right_pad = 104
        self.create_text(tx, 18, text=self._cut(r["name"], w - tx - right_pad), anchor="w",
                         fill=T.MUTED if done else T.TXT, font=T.font(9.5, "bold"))
        self.create_text(tx, 34, text=self._cut(self._sub(r), w - tx - right_pad), anchor="w", fill=T.DIM,
                         font=T.font(7.6))
        bx2 = w - 16
        bx1 = tx
        by = h - 15
        self.create_line(bx1, by, bx2, by, fill=T.mix(base, "#ffffff", 0.06), width=3)
        if ratio > 0:
            self.create_line(bx1, by, bx1 + (bx2 - bx1) * min(1, ratio), by, fill=accent, width=3)
        if not done and r.get("plan_kind") != "nenhum":
            x1, y1, x2, y2 = self._plan_box(w)
            fill = T.AMBER if self._plan_hot else T.mix(base, T.AMBER, 0.2)
            T.round_rect(self, x1, y1, x2, y2, 8, fill=fill, outline="")
            self.create_text((x1 + x2) / 2, (y1 + y2) / 2 + 0.5, text="Planear rota",
                             fill=T.ON_ACCENT if self._plan_hot else T.AMBER2, font=T.font(7.8, "bold"))
        elif done:
            self.create_text(w - 16, h / 2, text=_fmt_date(r["unlocked_at"]) or "concluída", anchor="e",
                             fill=T.DIM, font=T.font(7.4))
        else:
            # Sem rota possivel: diz-se logo, em vez de deixar um vazio.
            self.create_text(w - 16, h / 2, text="no jogo", anchor="e", fill=T.DIM,
                             font=T.font(7.4))

    def _sub(self, r):
        bits = []
        if r["max"] > 1:
            bits.append("%d/%d" % (r["current"], r["max"]))
        if r["dlc_labels"]:
            bits.append(", ".join(r["dlc_labels"]))
        bits.append(SOURCE_LABEL.get(r["source"], ""))
        return "  ·  ".join(bits)

    def _cut(self, text, width):
        font = T.font(9.5, "bold")
        if T.measure(font, text) <= width:
            return text
        while text and T.measure(font, text + "…") > width:
            text = text[:-1]
        return text + "…"


class AchievementsView(tk.Frame):
    """Conquistas do ETS2 lidas da Steam e cruzadas com o save do jogo."""

    def __init__(self, master, on_plan=None, on_refresh=None, on_select=None):
        super().__init__(master, bg=T.BG)
        self.on_plan = on_plan or (lambda row: None)
        self.on_refresh = on_refresh
        self.on_select = on_select or (lambda row: None)
        self.snapshot = None
        self.filter = "todas"
        self.group = "todos"
        self.cards = []
        self._rows_shown = []
        self._cards_pendentes = set()
        self._cards_after = None
        self._cols = 0
        self._laying = False
        self._layout_after = None
        self._layout_gen = 0
        self._last_width = 0
        self._band = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self._build_head()
        self._build_filters()
        self._build_list()

    def _build_head(self):
        head = tk.Frame(self, bg=T.BG)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        head.grid_columnconfigure(1, weight=1)
        ring = tk.Canvas(head, width=110, height=110, bg=T.BG, highlightthickness=0, bd=0)
        ring.grid(row=0, column=0, rowspan=2, sticky="w")
        self.ring = ring
        info = tk.Frame(head, bg=T.BG)
        info.grid(row=0, column=1, rowspan=2, sticky="nw", padx=(16, 12))
        self.big = tk.Label(info, text="—", bg=T.BG, fg=T.TXT, font=T.font(20, "bold"))
        self.big.pack(anchor="w")
        self.source_lbl = tk.Label(info, text="a ler…", bg=T.BG, fg=T.MUTED, font=T.font(8.3),
                                   justify="left", anchor="w", width=52)
        self.source_lbl.pack(anchor="w", pady=(3, 0))
        stats = tk.Frame(head, bg=T.BG)
        stats.grid(row=0, column=2, rowspan=2, sticky="ne")
        self.stat_cells = {}
        for key, title in (("done", "Concluídas"), ("left", "Faltam"), ("part", "Em progresso")):
            cell = tk.Frame(stats, bg=T.mix(T.BG, "#ffffff", 0.03), highlightthickness=1,
                            highlightbackground=T.LINE)
            cell.pack(side="left", padx=(6, 0))
            inner = tk.Frame(cell, bg=cell.cget("bg"))
            inner.pack(padx=13, pady=8)
            tk.Label(inner, text=title.upper(), bg=inner.cget("bg"), fg=T.DIM,
                     font=T.font(6.6, "bold")).pack(anchor="w")
            val = tk.Label(inner, text="—", bg=inner.cget("bg"), fg=T.TXT, font=T.mono_font(13, "bold"),
                           width=5, anchor="w")
            val.pack(anchor="w")
            self.stat_cells[key] = val
        btn = RBtn(stats, text="Atualizar", command=self._refresh, height=34, radius=9,
                   fill=T.RAISE, hover=T.LINE2, fg=T.MUTED, font=T.font(8.6, "bold"), padx=14)
        btn.pack(side="left", padx=(10, 0))

    def _build_filters(self):
        bar = tk.Frame(self, bg=T.BG)
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.seg = Segmented(bar, list(FILTERS), value="todas", command=self._on_filter, height=34)
        self.seg.pack(side="left", fill="x", expand=True)
        self.group_chips = tk.Frame(bar, bg=T.BG)
        self.group_chips.pack(side="left", padx=(12, 0))

    def _build_list(self):
        wrap = tk.Frame(self, bg=T.LINE)
        wrap.grid(row=2, column=0, sticky="nsew")
        holder = tk.Frame(wrap, bg=T.PANEL)
        holder.pack(fill="both", expand=True, padx=1, pady=1)
        self.canvas = tk.Canvas(holder, bg=T.PANEL, highlightthickness=0, bd=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        # barra fina desenhada com tokens: a tk.Scrollbar nativa do Windows
        # ignora bg/troughcolor e aparecia cinzenta no tema claro
        self.sb = tk.Canvas(holder, bg=T.PANEL, highlightthickness=0, bd=0, width=6)
        self.sb.pack(side="right", fill="y")
        self.sb.bind("<Configure>", lambda e: self._paint_sb())
        self.sb.bind("<Button-1>", self._sb_arrastar)
        self.sb.bind("<B1-Motion>", self._sb_arrastar)
        self.canvas.configure(yscrollcommand=self._on_yview)
        self.inner = tk.Frame(self.canvas, bg=T.PANEL)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner)
        self.canvas.bind("<Configure>", self._on_canvas)
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))
        self.empty = tk.Label(self.canvas, text="A ler as conquistas da Steam e do save…",
                              bg=T.PANEL, fg=T.DIM, font=T.font(9))
        self.empty.place(relx=0.5, rely=0.3, anchor="center")

    def _on_inner(self, _e=None):
        # A area rolavel e calculada a partir do numero de linhas, nao do
        # bbox: os cartoes fora da vista ja nao existem como widgets.
        self._settle()

    def _on_yview(self, first, last):
        self._paint_sb(float(first), float(last))
        if self._laying:
            return
        # ao rolar, aparecem cartoes novos: calma, so o que ficou a vista.
        # Se a banda visivel nao mudou (so a scrollregion assentou), nao vale
        # a pena mexer na grelha outra vez.
        band = self._card_band((0, 2))
        if band == getattr(self, "_band", None):
            return
        self._band = band
        self._forget_far_cards()
        self._ensure_near_cards()

    def _paint_sb(self, first=None, last=None):
        """Desenha a pega da barra de scroll no canvas de 6 px."""
        bar = getattr(self, "sb", None)
        if bar is None:
            return
        try:
            if not bar.winfo_exists():
                return
            bar.delete("all")
            if first is None or last is None:
                first, last = self.canvas.yview()
            altura = bar.winfo_height()
            if last - first >= 0.999 or altura <= 4:
                return
            y0 = max(2.0, first * altura + 1)
            y1 = min(altura - 2.0, last * altura - 1)
            if y1 - y0 < 18:
                y1 = y0 + 18
            T.round_rect(bar, 1, y0, 5, y1, 2,
                         fill=T.mix(T.PANEL, T.MUTED, 0.55), outline="")
        except tk.TclError:
            pass

    def _sb_arrastar(self, evento):
        """Clicar/arrastar na barra move a lista (o Tk não faz isto sozinho)."""
        try:
            altura = max(1, self.sb.winfo_height())
            first, last = self.canvas.yview()
            tamanho = max(0.0, last - first)
            topo = max(0.0, min(1.0 - tamanho, evento.y / altura - tamanho / 2))
            self.canvas.yview_moveto(topo)
        except tk.TclError:
            pass

    def _card_band(self, margin):
        """Intervalo de cartoes que vale a pena desenhar (vista + margem).

        A conta e feita em pixeis (canvasy), não em fracoes do yview: misturar
        as duas coisas dava bandas erradas e, ao esconder/mostrar cartoes, a
        scrollregion mudava de tamanho e o yview disparava outra vez — um ciclo
        que passava dos 300 redraws por segundo e bloqueava a janela.
        """
        total = GAP + CARD_H
        try:
            top = max(0.0, self.canvas.canvasy(0))
        except tk.TclError:
            return 0, len(getattr(self, "_rows_shown", ()))
        bottom = top + max(1, self.canvas.winfo_height())
        cols = max(1, self._cols)
        first = max(0, int(top // total) - margin[0])
        last = int(bottom // total) + 1 + margin[1]
        return first * cols, min(len(self._rows_shown), last * cols)

    def _forget_far_cards(self):
        """Cartoes bem fora da vista: saem da grelha (ficam em cache, sem desenhar)."""
        total = GAP + CARD_H
        try:
            top = max(0.0, self.canvas.canvasy(0))
        except tk.TclError:
            return
        bottom = top + max(1, self.canvas.winfo_height())
        cols = max(1, self._cols)
        first = max(0, int(top // total) - 4)
        last = int(bottom // total) + 6
        need = len(getattr(self, "_rows_shown", ()))
        for i, card in enumerate(self.cards[:need]):
            if card is None:
                continue
            row = i // cols
            if (row < first or row > last) and card.winfo_manager():
                card.grid_remove()
            elif first <= row <= last and not card.winfo_manager():
                card.grid()
                card.redraw()

    def _card_para(self, idx):
        """Cria o cartao so quando ele chega perto da vista.

        Criar os 114 cartoes de uma vez custava ~240 ms; com criacao a pedido
        existem apenas os que estao a vista (e os que ja passaram por ela).
        """
        while len(self.cards) <= idx:
            self.cards.append(None)
        card = self.cards[idx]
        if card is None:
            card = AchievementCard(self.inner, {"done": True, "ratio": 1, "max": 1, "current": 1,
                                                "name": "", "dlc_labels": [], "source": "",
                                                "unlocked_at": 0, "plan_kind": "nenhum"},
                                   self.on_plan, self.on_select)
            self.cards[idx] = card
        rows = self._rows_shown
        if idx < len(rows):
            card.row = rows[idx]
        return card

    def _ensure_near_cards(self):
        pendentes = getattr(self, "_cards_pendentes", None)
        if pendentes is None:
            pendentes = set()
            self._cards_pendentes = pendentes
        for idx in range(*self._card_band((0, 2))):
            card = self.cards[idx] if idx < len(self.cards) else None
            if card is None or not card.winfo_manager():
                pendentes.add(idx)
        self._bombear_cards()

    def _bombear_cards(self):
        """Monta os cartoes em grupos de 3: a geometria do Tk respira entre eles."""
        self._cards_after = None
        pendentes = getattr(self, "_cards_pendentes", None)
        if not pendentes:
            return
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        cols = max(1, self._cols)
        for idx in sorted(pendentes)[:3]:
            pendentes.discard(idx)
            card = self._card_para(idx)
            if not card.winfo_manager():
                card.grid(row=idx // cols, column=idx % cols, sticky="ew",
                          padx=(10, 4), pady=GAP // 2)
            card.redraw()
        if pendentes:
            try:
                self._cards_after = self.after(4, self._bombear_cards)
            except tk.TclError:
                self._cards_after = None

    def _on_canvas(self, e):
        self.canvas.itemconfigure(self.win, width=e.width)
        cols = max(1, (e.width - 20) // COL_W)
        # O <Configure> volta a chegar mal o _layout mexe na grelha, e alternar
        # entre 3 e 4 colunas por 1 px fazia um ciclo infinito. So muda de
        # grelha com um salto de largura a serio e nunca reentra.
        if cols == self._cols or abs(e.width - self._last_width) < 12:
            return
        self._cols = cols
        self._last_width = e.width
        self._layout(reiniciar=True)

    def _wheel(self, e):
        first, last = self.canvas.yview()
        if last - first < 0.999:
            self.canvas.yview_scroll(int(-e.delta / 120), "units")

    def set_snapshot(self, snapshot, relayout=True):
        """Actualiza os dados; relayout=False quando a lista já foi montada."""
        self.snapshot = snapshot
        summ = snapshot.summary()
        pct = summ["done"] / max(1, summ["total"])
        self._draw_ring(pct)
        self.big.configure(text="%d de %d conquistas" % (summ["done"], summ["total"]))
        partes = []
        if snapshot.steam_ok:
            conta = (snapshot.steam or {}).get("account") or ""
            partes.append("Lidas da Steam (conta %s), com os progressos reais." % conta if conta
                          else "Lidas da Steam, com os progressos reais.")
        else:
            partes.append("Steam não encontrada — nenhuma conquista é dada como feita sem prova.")
        save = snapshot.save
        prof = (save or {}).get("profile") or {}
        nome = prof.get("name") or "perfil"
        if snapshot.save_ok:
            if save.get("garages"):
                partes.append("Save %s lido: %s garagens, %s, sede em %s."
                              % (nome, save["garages"], _plural(save["drivers"], "condutor", "condutores"),
                                 str(save["hq_city"]).title()))
            else:
                partes.append("Save %s lido." % nome)
        else:
            partes.append("Save do jogo não encontrado — abre o ETS2 uma vez para eu o encontrar.")
        self.source_lbl.configure(text="\n".join(partes))
        self.stat_cells["done"].configure(text=str(summ["done"]), fg=T.GREEN)
        self.stat_cells["left"].configure(text=str(summ["left"]), fg=T.TXT)
        self.stat_cells["part"].configure(text=str(summ["partial"]), fg=T.AMBER)
        self._build_group_chips()
        if relayout:
            self._layout(reiniciar=True)
        else:
            self._refresh_cards()

    def _refresh_cards(self):
        """Recoloca só os cartoes cujos dados mudaram (sem medir a grelha toda)."""
        rows = self._visible()
        for i, card in enumerate(self.cards):
            if card is None:
                continue
            if i < len(rows):
                if card.row != rows[i]:
                    card.row = rows[i]
                    card._sig = None
                    if card.winfo_manager():
                        card.redraw()
            elif card.winfo_manager():
                card.grid_forget()
        self._settle()

    def _draw_ring(self, pct):
        c = self.ring
        c.delete("all")
        cx, cy, r = 55, 55, 45
        c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=T.PANEL2, width=10)
        if pct > 0.001:
            c.create_arc(cx - r, cy - r, cx + r, cy + r, start=90, extent=-359.9 * pct, style="arc",
                         outline=T.AMBER, width=10)
        c.create_text(cx, cy - 6, text="%d%%" % round(pct * 100), fill=T.TXT, font=T.mono_font(19, "bold"))
        c.create_text(cx, cy + 16, text="completo", fill=T.DIM, font=T.font(7.2))

    def _build_group_chips(self):
        if self.snapshot is None:
            return
        for child in self.group_chips.winfo_children():
            child.destroy()
        groups = self.snapshot.by_group()
        opts = [(str(g), A.GROUP_LABEL.get(g, str(g))) for g in A.GROUP_ORDER if groups.get(g)]
        for key, label in [("todos", "Todos")] + opts[:4]:
            active = self.group == key
            p = RBtn(self.group_chips, text=label, command=lambda k=key: self._on_group(k), height=30,
                     radius=15, padx=12, font=T.font(8, "bold"),
                     fill=T.mix(T.AMBER, T.PANEL, 0.82) if active else T.RAISE,
                     hover=T.mix(T.AMBER, T.PANEL, 0.72) if active else T.LINE2,
                     fg=T.AMBER2 if active else T.MUTED)
            p.pack(side="left", padx=(0, 6))

    def _on_filter(self, key):
        self.filter = key
        self._layout(reiniciar=True)

    def _on_group(self, key):
        self.group = key
        self._build_group_chips()
        self._layout(reiniciar=True)

    def _refresh(self):
        if self.on_refresh:
            self.on_refresh(self)

    def _visible(self):
        rows = self.snapshot.rows if self.snapshot else []
        if self.group != "todos":
            rows = [r for r in rows if str(r["group"]) == self.group]
        if self.filter == "faltam":
            rows = [r for r in rows if not r["done"]]
        elif self.filter == "feitas":
            rows = [r for r in rows if r["done"]]
        elif self.filter == "quase":
            rows = [r for r in rows if not r["done"] and r["ratio"] > 0]
        rows = sorted(rows, key=lambda r: (r["done"], -round(r["ratio"], 3),
                                           A.GROUP_ORDER.index(r["group"])
                                           if r["group"] in A.GROUP_ORDER else 99))
        return rows

    def _layout(self, reiniciar=False):
        """Monta so os cartoes que estao a vista.

        Antes eram 114 cartoes (cada um com canvas e varios itens) criados e
        desenhados de uma vez: ~240 ms de interface parada. Agora a grelha
        tem a altura toda, mas os widgets nascem quando chegam perto da vista.
        """
        if self.snapshot is None:
            return
        rows = self._visible()
        self._rows_shown = rows
        need = len(rows)
        cols = max(1, self._cols)
        if self._cards_after is not None:
            try:
                self.after_cancel(self._cards_after)
            except Exception:
                pass
            self._cards_after = None
        self._cards_pendentes = set()
        for card in self.cards:
            if card is not None and card.winfo_manager():
                card.grid_forget()
        if len(self.cards) > need:
            for card in self.cards[need:]:
                if card is not None:
                    try:
                        card.destroy()
                    except tk.TclError:
                        pass
            del self.cards[need:]
        for c in range(12):
            self.inner.grid_columnconfigure(c, weight=1 if c < cols else 0)
        # As linhas sem cartao continuam a reservar a altura. Sem isto, ao
        # rolar para o meio as linhas de cima colapsavam e os cartoes ficavam
        # fora da area do frame (a lista aparecia vazia).
        linhas = (need + cols - 1) // cols
        antes = getattr(self, "_linhas_grid", 0)
        for r in range(linhas):
            self.inner.grid_rowconfigure(r, minsize=CARD_H + GAP)
        for r in range(linhas, antes):
            self.inner.grid_rowconfigure(r, minsize=0)
        self._linhas_grid = linhas
        if need == 0:
            self.empty.configure(text="Nada nesta vista — experimenta outro filtro.")
            self.empty.place(relx=0.5, rely=0.3, anchor="center")
            self.canvas.yview_moveto(0)
            self._settle()
            return
        self.empty.place_forget()
        self._band = None
        self._settle()
        self._ensure_near_cards()
        self._forget_far_cards()
        self.canvas.yview_moveto(0)
        # A primeira passagem desenha antes de a grelha ter largura definitiva;
        # esta repeticao, ja com a geometria assente, acerta os cartoes visiveis
        # sem o custo de um <Configure> por cartao.
        self.after_idle(self._redraw_visiveis)

    def _redraw_visiveis(self):
        for idx in range(*self._card_band((0, 1))):
            if idx < len(self.cards) and self.cards[idx] is not None \
                    and self.cards[idx].winfo_manager():
                self.cards[idx].redraw()

    def _settle(self):
        """Altura total da lista, mesmo com os cartoes distantes por criar."""
        if not self.winfo_exists():
            return
        rows = len(getattr(self, "_rows_shown", ()))
        cols = max(1, self._cols)
        linhas = max(1, (rows + cols - 1) // cols)
        altura = max(1, linhas * (CARD_H + GAP))
        largura = max(1, self.canvas.winfo_width())
        self.canvas.configure(scrollregion=(0, 0, largura, altura))

    def refresh_text(self, text):
        self.source_lbl.configure(text=text)
        if self.snapshot is None:
            self.empty.configure(text="Sem dados de conquistas neste PC.")

