"""Widgets desenhados para o tema escuro (sem ttk)."""
from __future__ import annotations

import time
import tkinter as tk

from . import theme as T


class ScrollFrame(tk.Frame):
    """Frame com barra de scroll só quando o conteudo não cabe."""

    def __init__(self, master, bg=None, width=8, height=None):
        bg = bg or master.cget("bg")
        super().__init__(master, bg=bg)
        self._bg = bg
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, width=width)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.bar = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, width=4)
        self.bar.pack(side="right", fill="y")
        self._bar_on = True
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        if height:
            # lista curta a meio de um painel: fica com a altura pedida
            self.configure(height=height)
            self.pack_propagate(False)
        self.inner.bind("<Configure>", lambda e: self._sync())
        self.canvas.bind("<Configure>", lambda e: self._sync())
        # bind_all so com o rato em cima da lista: o resto do app fica intacto
        self.bind("<Enter>", lambda e: self.bind_all("<MouseWheel>", self._wheel))
        self.bind("<Leave>", lambda e: self.unbind_all("<MouseWheel>"))
        self.canvas.bind("<Button-4>", lambda e: self._rolar(-46))
        self.canvas.bind("<Button-5>", lambda e: self._rolar(46))
        self._alvo_px = None
        self._sanim = None

    # -- geometria ------------------------------------------------------
    def _sync(self):
        need = self.inner.winfo_reqheight()
        view = self.canvas.winfo_height()
        self.canvas.itemconfigure(self._win, width=self.canvas.winfo_width())
        self.canvas.configure(scrollregion=(0, 0, self.canvas.winfo_width(), max(need, view)))
        self._paint_thumb(need, view)

    def _paint_thumb(self, need, view):
        self.bar.delete("all")
        if need <= view or view <= 1:
            # Cabe: a barra desaparece por completo (largura 0), sem deixar
            # uma faixa vazia de 4 px a roubar espaco ao conteudo.
            if self._bar_on:
                self._bar_on = False
                self.bar.configure(width=0)
            return
        if not self._bar_on:
            self._bar_on = True
            self.bar.configure(width=4)
        first, last = self.canvas.yview()
        y0, y1 = first * view + 2, last * view - 2
        if y1 - y0 < 18:
            y1 = y0 + 18
        # Tom tirado do tema: a barra nao pode ser uma cor fixa no claro/escuro.
        cor = T.mix(self._bg, T.MUTED, 0.55)
        T.round_rect(self.bar, 0, y0, 4, y1, 2, fill=cor, outline="")

    def scroll(self, units):
        self.canvas.yview_scroll(units, "units")
        self._paint_thumb(self.inner.winfo_reqheight(), self.canvas.winfo_height())

    # -- scroll suave ----------------------------------------------------
    def _pixel_topo(self):
        top, _ = self.canvas.yview()
        return top * max(1, self.inner.winfo_reqheight())

    def _rolar(self, pixeis):
        """Acumula o destino e anima: a roda rola em vez de saltar."""
        if self.inner.winfo_reqheight() <= self.canvas.winfo_height():
            return
        total = max(1, self.inner.winfo_reqheight())
        vis = self.canvas.winfo_height()
        base = self._alvo_px if self._alvo_px is not None else self._pixel_topo()
        self._alvo_px = max(0, min(total - vis, base + pixeis))
        if self._sanim is None:
            self._passo_scroll()

    def _passo_scroll(self):
        self._sanim = None
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        total = max(1, self.inner.winfo_reqheight())
        diff = self._alvo_px - self._pixel_topo()
        if abs(diff) < 1.5:
            self.canvas.yview_moveto(self._alvo_px / total)
            self._alvo_px = None
        else:
            self.canvas.yview_moveto((self._pixel_topo() + diff * 0.34) / total)
            self._sanim = self.after(16, self._passo_scroll)
        self._paint_thumb(self.inner.winfo_reqheight(), self.canvas.winfo_height())

    def _wheel(self, event):
        self._rolar(46 if event.delta > 0 else -46)

# ------------------------------------------------------------------ botao
class RBtn(tk.Canvas):
    """Botao com cantos arredondados, hover e pressed."""

    def __init__(self, master, text="", command=None, width=None, height=38, radius=10,
                 fill=None, hover=None, fg=None, font=None, border=None,
                 bg=None, padx=18, anchor_icon=None):
        bg = bg or master.cget("bg")
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, height=height, width=width or 10)
        self._text = text
        self._cmd = command
        self._radius = radius
        fill = fill or T.AMBER
        self._fill = fill
        self._hover = hover or T.lighten(fill, 0.12)
        self._fg = fg or T.ON_ACCENT
        self._font = font or T.font(10, "bold")
        self._border = border
        self._padx = padx
        self._enabled = True
        self._state_ = "normal"
        self._icon = anchor_icon
        self._t = 0.0            # 0 = repouso, 1 = hover (transicao animada)
        self._target = 0.0
        self._anim = None
        self._focus = False      # foco do teclado: anel de 1 px em T.AMBER2
        w = width or (T.measure(self._font, text) + padx * 2 + (18 if anchor_icon else 0))
        self._base_w = w
        self.configure(width=w, height=height)
        self.bind("<Enter>", lambda e: self._set("hover"))
        self.bind("<Leave>", lambda e: self._set("normal"))
        self.bind("<Button-1>", lambda e: self._set("press"))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<FocusIn>", lambda e: self._set_focus(True))
        self.bind("<FocusOut>", lambda e: self._set_focus(False))
        self.bind("<Return>", lambda e: self._invoke())
        self.bind("<space>", lambda e: self._invoke())
        self.configure(cursor="hand2", takefocus=1)
        self._draw()

    def _set(self, st):
        if not self._enabled and st != "normal":
            return                     # desactivado nao reage ao rato
        self._state_ = st
        self._target = 1.0 if st == "hover" else 0.0
        self._animar()

    def _set_focus(self, valor):
        self._focus = bool(valor)
        self._draw()

    def _invoke(self):
        """Enter/espaco: o mesmo que largar o rato com o botao activo."""
        if self._enabled and self._cmd:
            self._cmd()
        return "break"

    def _animar(self):
        """Leva o brilho do hover de onde esta até ao alvo em passos suaves.

        Um hover seco (troca instantanea de cor) parece duro; 3 a 5 fotogramas
        de 16 ms dao a sensacao de material que responde.
        """
        if self._anim is not None:
            try:
                self.after_cancel(self._anim)
            except tk.TclError:
                pass
            self._anim = None
        self._passo()

    def _passo(self):
        self._anim = None
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        diff = self._target - self._t
        if abs(diff) < 0.02:
            self._t = self._target
        else:
            self._t += diff * 0.38
            self._anim = self.after(16, self._passo)
        self._draw()

    def _release(self, e):
        if not self._enabled:
            return                     # um botao desactivado nao dispara nada
        if self._state_ == "press" and self._cmd:
            self._state_ = "hover"
            self._draw()
            self._cmd()

    def set_text(self, text):
        if text == self._text and self._base_w > 10:
            return                     # nada mudou: nao repinta
        self._text = text
        need = T.measure(self._font, text) + self._padx * 2
        self._base_w = max(self._base_w, need)
        self.configure(width=self._base_w)
        self._draw()

    def restyle(self, fill=None, hover=None, fg=None, border=None):
        before = (self._fill, self._fg, self._border)
        if fill:
            self._fill = fill
            self._hover = hover or T.lighten(fill, 0.1)
        if hover:
            self._hover = hover
        if fg:
            self._fg = fg
        if border is not None:
            self._border = border
        if (self._fill, self._fg, self._border) != before:
            self._draw()

    def set_enabled(self, enabled):
        if enabled == self._enabled:
            return                     # nada mudou: nao repinta
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        if not enabled:
            # Um botao que e desactivado a meio do hover nao pode voltar
            # "aceso" quando for reactivado.
            if self._anim is not None:
                try:
                    self.after_cancel(self._anim)
                except tk.TclError:
                    pass
                self._anim = None
            self._state_ = "normal"
            self._target = 0.0
            self._t = 0.0
        self._draw()

    def _draw(self):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        self.delete("all")
        w = self.winfo_width() or int(self.cget("width"))
        h = self.winfo_height() or int(self.cget("height"))
        if w < 4 or h < 4:
            return
        fill = self._fill
        if not self._enabled:
            # Desactivado continua legivel: o fundo aproxima-se da superficie
            # e o texto afasta-se do acento vivo, mas nao desaparece.
            fill = T.mix(self._fill, T.PANEL2, 0.86)
        elif self._state_ == "press":
            fill = T.darken(self._fill, 0.14)
        else:
            fill = T.mix(self._fill, self._hover, self._t)
        border = self._border
        if border and not self._enabled:
            border = T.mix(border, T.PANEL2, 0.6)
        r = min(self._radius, h // 2)
        if border:
            T.round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, r, fill=border, outline="")
            T.round_rect(self, 1.5, 1.5, w - 1.5, h - 1.5, r - 1, fill=fill, outline="")
        else:
            T.round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, r, fill=fill, outline="")
        # brilho superior
        T.round_rect(self, 1.5, 1.2, w - 1.5, h * 0.52, r - 1,
                     fill=T.lighten(fill, 0.06), outline="")
        T.round_rect(self, 1.5, h * 0.5, w - 1.5, h - 1.5, r - 1, fill=fill, outline="")
        if self._focus and self._enabled:
            T.round_rect(self, 1.5, 1.5, w - 1.5, h - 1.5, max(2, r - 1),
                         fill="", outline=T.AMBER2, width=1)
        fg = self._fg if self._enabled else T.mix(self._fg, T.MUTED, 0.9)
        self.create_text(w / 2, h / 2 + 0.5, text=self._text, fill=fg, font=self._font)


class Pill(RBtn):
    def __init__(self, master, *a, **kw):
        kw.setdefault("height", 34)
        kw.setdefault("radius", 17)
        kw.setdefault("font", T.font(9.5, "bold"))
        # 16 px de cada lado: com 14 o texto colava ao canto arredondado.
        kw.setdefault("padx", 16)
        kw.setdefault("fill", T.RAISE)
        kw.setdefault("hover", T.LINE2)
        kw.setdefault("fg", T.MUTED)
        super().__init__(master, *a, **kw)


# --------------------------------------------------------------- cartao
def card(master, bg=None, line=None, pad=0):
    """Frame com aparencia de cartao (borda de 1px)."""
    bg = bg or T.PANEL
    line = line or T.LINE
    outer = tk.Frame(master, bg=line)
    inner = tk.Frame(outer, bg=bg)
    inner.pack(fill="both", expand=True, padx=1, pady=1)
    if pad:
        inner.configure(padx=0)
    return outer, inner
# ------------------------------------------------------------ segmentado
class Segmented(tk.Canvas):
    def __init__(self, master, options, value=None, command=None, height=36, bg=None, font=None):
        bg = bg or master.cget("bg")
        self._font = font or T.font(9.5, "bold")
        # Todas as opcoes ficam com a largura da mais larga: sem isto os
        # segmentos tremem de largura ao trocar de vista.
        self._seg_w = max(T.measure(self._font, label) for _, label in options) + 24
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, height=height,
                         width=max(10, self._seg_w * len(options) + 2))
        self.options = options  # [(key, label)]
        self.value = value or options[0][0]
        self.command = command
        self.enabled = True
        self._pos = float(self._indice(self.value))   # thumb em unidades de segmento
        self._anim = None
        self._focus = False
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Button-1>", self._click)
        self.bind("<FocusIn>", lambda e: self._focar(True))
        self.bind("<FocusOut>", lambda e: self._focar(False))
        self.bind("<Left>", lambda e: self._mover(-1))
        self.bind("<Right>", lambda e: self._mover(1))
        self.configure(cursor="hand2", takefocus=1)

    def _indice(self, key):
        for i, (k, _) in enumerate(self.options):
            if k == key:
                return i
        return 0

    def set(self, value, notify=False):
        self.value = value
        self._animar(self._indice(value))
        if notify and self.command:
            self.command(value)

    def set_enabled(self, enabled):
        """Tranca o controlo (as cargas pesadas não encadeiam, por exemplo)."""
        self.enabled = bool(enabled)
        try:
            self.configure(cursor="hand2" if self.enabled else "arrow")
        except tk.TclError:
            return
        self._draw()

    def _focar(self, valor):
        self._focus = bool(valor)
        self._draw()

    def _mover(self, passo):
        """Setas esquerda/direita mudam a selecao sem largar o teclado."""
        if not self.enabled or not self.options:
            return "break"
        i = max(0, min(len(self.options) - 1, self._indice(self.value) + passo))
        key = self.options[i][0]
        if key != self.value:
            self.set(key, notify=True)
        return "break"

    def _click(self, e):
        if not self.enabled:
            return
        self.focus_set()
        n = len(self.options)
        w = self.winfo_width()
        idx = min(n - 1, int(e.x / (w / n)))
        key = self.options[idx][0]
        if key != self.value:
            self.set(key, notify=True)

    def _animar(self, idx):
        """Desliza o realce do segmento activo até ao escolhido em 120 ms."""
        alvo = float(idx)
        if self._anim is not None:
            try:
                self.after_cancel(self._anim)
            except tk.TclError:
                pass
            self._anim = None
        origem = self._pos
        inicio = time.monotonic()
        duracao = 0.120

        def passo():
            self._anim = None
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            t = min(1.0, (time.monotonic() - inicio) / duracao)
            # suavizacao no inicio e no fim (smoothstep)
            e = t * t * (3 - 2 * t)
            self._pos = origem + (alvo - origem) * e
            if t < 1.0:
                self._anim = self.after(15, passo)
            self._draw()

        passo()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 10:
            return
        T.round_rect(self, 0, 0, w, h, 11, fill=T.PANEL2, outline=T.LINE)
        if self._focus and self.enabled:
            T.round_rect(self, 1, 1, w - 1, h - 1, 10,
                         fill="", outline=T.AMBER2, width=1)
        n = len(self.options)
        seg = w / n
        # thumb flutuante: desliza entre segmentos em vez de saltar
        x1 = self._pos * seg + 3
        x2 = (self._pos + 1) * seg - 3
        if x2 > x1:
            fill = T.mix(T.AMBER, T.PANEL, 0.82) if self.enabled else T.mix(T.AMBER, T.PANEL, 0.88)
            T.round_rect(self, x1, 3, x2, h - 3, 8, fill=fill, outline=T.mix(T.AMBER, T.PANEL, 0.55))
        perto = max(0, min(n - 1, int(round(self._pos))))
        for i, (key, label) in enumerate(self.options):
            if i == perto:
                color = T.AMBER2 if self.enabled else T.MUTED
            else:
                color = T.MUTED if self.enabled else T.DIM
            self.create_text(i * seg + seg / 2, h / 2, text=label, fill=color, font=self._font)


class ProfileGrid(tk.Frame):
    """Grelha de perfis de viagem (2 colunas), um escolhido de cada vez.

    O Segmented de 3 opcoes ja nao servia para cinco perfis: cinco etiquetas
    numa linha ficavam esmagadas. Aqui cada perfil tem um botao inteiro e o
    escolhido fica em amber, por isso le-se de relance qual esta ativo.
    """

    def __init__(self, master, options, value=None, command=None, columns=2, bg=None):
        bg = bg or master.cget("bg")
        super().__init__(master, bg=bg)
        self.options = list(options)          # [(key, label)]
        self.value = value or self.options[0][0]
        self.command = command
        self.buttons = {}
        for i, (key, label) in enumerate(self.options):
            botao = RBtn(self, text=label, command=lambda k=key: self._escolher(k),
                         height=30, radius=8, padx=8, font=T.font(8.6, "bold"), bg=bg)
            botao.grid(row=i // columns, column=i % columns, sticky="ew",
                       padx=(0 if i % columns == 0 else 4, 0), pady=3)
            self.buttons[key] = botao
        for c in range(columns):
            self.grid_columnconfigure(c, weight=1)
        self._pintar()

    def _escolher(self, key):
        if key != self.value:
            self.set(key, notify=True)

    def set(self, key, notify=False):
        """Compativel com o Segmented: mover a escolha sem (ou com) aviso."""
        if key not in self.buttons:
            return
        self.value = key
        self._pintar()
        if notify and self.command:
            self.command(key)

    def _pintar(self):
        for key, botao in self.buttons.items():
            on = key == self.value
            botao.restyle(
                fill=T.mix(T.PANEL, T.AMBER, 0.86) if on else T.mix(T.PANEL, "#ffffff", 0.04),
                hover=T.mix(T.PANEL, T.AMBER, 0.94) if on else T.RAISE,
                fg=T.ON_ACCENT if on else T.MUTED,
                border=T.AMBER2 if on else T.LINE)


# ---------------------------------------------------------------- switch
class Switch(tk.Canvas):
    def __init__(self, master, text="", value=False, command=None, bg=None):
        bg = bg or master.cget("bg")
        self._font = T.font(9)
        self._text = text
        width = T.measure(self._font, text) + 50
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, width=width, height=26)
        self.value = value
        self.command = command
        self.enabled = True
        self._kp = 30.0 if value else 9.0   # posicao do knob (animada)
        self._kanim = None
        self._focus = False
        self.configure(cursor="hand2", takefocus=1)
        self.bind("<Button-1>", self._toggle)
        self.bind("<FocusIn>", lambda e: self._focar(True))
        self.bind("<FocusOut>", lambda e: self._focar(False))
        self.bind("<space>", lambda e: self._invoke())
        self.bind("<Return>", lambda e: self._invoke())
        self._draw()

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        try:
            self.configure(cursor="hand2" if self.enabled else "arrow")
        except tk.TclError:
            return
        self._draw()

    def _focar(self, valor):
        self._focus = bool(valor)
        self._draw()

    def _invoke(self):
        self._toggle()
        return "break"

    def _toggle(self, _=None):
        if not self.enabled:
            return
        self.value = not self.value
        self._animar()
        if self.command:
            self.command(self.value)

    def _animar(self):
        """Desliza o knob do switch em vez de o teleportar."""
        if self._kanim is not None:
            try:
                self.after_cancel(self._kanim)
            except tk.TclError:
                pass
            self._kanim = None

        def passo():
            self._kanim = None
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            alvo = 30.0 if (self.value and self.enabled) else 9.0
            diff = alvo - self._kp
            if abs(diff) < 0.6:
                self._kp = alvo
            else:
                self._kp += diff * 0.45
                self._kanim = self.after(16, passo)
            self._draw()

        passo()

    def set(self, value):
        self.value = bool(value)
        self._draw()

    def _draw(self):
        self.delete("all")
        h = 22
        y = (26 - h) / 2
        on = self.value and self.enabled
        track = T.mix(T.AMBER, T.PANEL, 0.55) if on else T.PANEL2
        T.round_rect(self, 0.5, y, 38, y + h, h / 2, fill=track, outline=T.LINE2 if not on else T.mix(T.AMBER, T.PANEL, 0.3))
        if self._focus and self.enabled:
            T.round_rect(self, 0.5, y - 1.5, 38.5, y + h + 1.5, h / 2 + 1,
                         fill="", outline=T.AMBER2, width=1)
        cx = self._kp
        knob = T.ON_ACCENT if on else (T.DIM if self.enabled else T.mix(T.DIM, T.PANEL2, 0.55))
        self.create_oval(cx - 7, y + 4, cx + 7, y + h - 4, fill=knob, outline="")
        color = (T.TXT if self.value else T.MUTED) if self.enabled else T.DIM
        self.create_text(46, 13, text=self._text, anchor="w", fill=color, font=self._font)


# ---------------------------------------------------------------- slider
class Slider(tk.Canvas):
    def __init__(self, master, from_=0, to=100, value=50, command=None, height=30, bg=None):
        bg = bg or master.cget("bg")
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, height=height, width=10)
        self.from_, self.to, self.value = from_, to, value
        self.command = command
        self._dragging = False
        self._focus = False
        self.configure(cursor="hand2", takefocus=1)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<FocusIn>", lambda e: self._focar(True))
        self.bind("<FocusOut>", lambda e: self._focar(False))
        self.bind("<Left>", lambda e: self._mover(-1))
        self.bind("<Right>", lambda e: self._mover(1))
        self.bind("<Home>", lambda e: self._definir(min(self.from_, self.to)))
        self.bind("<End>", lambda e: self._definir(max(self.from_, self.to)))

    def _focar(self, valor):
        self._focus = bool(valor)
        self._draw()

    def _mover(self, passo):
        """Setas afinam o valor em 1/20 do intervalo."""
        self._definir(self.value + passo * (self.to - self.from_) / 20.0)
        return "break"

    def _definir(self, valor, notificar=True):
        lo, hi = min(self.from_, self.to), max(self.from_, self.to)
        self.value = max(lo, min(hi, valor))
        self._draw()
        if notificar and self.command:
            self.command(self.value)

    def _press(self, e):
        self.focus_set()
        self._dragging = True
        self._drag(e)

    def _drag(self, e):
        w = self.winfo_width()
        pad = 8
        t = max(0.0, min(1.0, (e.x - pad) / max(1, w - pad * 2)))
        self.value = self.from_ + t * (self.to - self.from_)
        self._draw()
        if self.command:
            self.command(self.value)

    def _release(self, _e=None):
        if not self._dragging:
            return
        self._dragging = False
        self._draw()                    # o balao do valor desaparece ao largar

    def set(self, value):
        self.value = value
        self._draw()

    @staticmethod
    def _fmt(valor):
        if abs(valor - round(valor)) < 0.05:
            return "%.0f" % valor
        return "%.1f" % valor

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height() or int(self.cget("height"))
        if w < 10:
            return
        pad = 8
        y = max(18, h - 8)              # deixa a faixa de cima para o balao
        t = max(0.0, min(1.0, (self.value - self.from_) /
                        max(1e-6, (self.to - self.from_))))
        x = pad + t * (w - pad * 2)
        if self._focus:
            T.round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, 8,
                         fill="", outline=T.AMBER2, width=1)
        T.round_rect(self, pad, y - 2.5, w - pad, y + 2.5, 2.5,
                     fill=T.LINE2, outline="")
        T.round_rect(self, pad, y - 2.5, max(pad + 5, x), y + 2.5, 2.5,
                     fill=T.AMBER, outline="")
        self.create_oval(x - 7, y - 7, x + 7, y + 7,
                         fill=T.AMBER2, outline=T.PANEL, width=2)
        if self._dragging:
            # Baliao mono 8.5 so enquanto o rato esta a arrastar.
            fonte = T.mono_font(8.5)
            texto = self._fmt(self.value)
            bw = max(28, T.measure(fonte, texto) + 14)
            bx = max(4, min(w - bw - 4, x - bw / 2))
            T.round_rect(self, bx, 1, bx + bw, 15, 5,
                         fill=T.PANEL2, outline=T.LINE2)
            self.create_text(bx + bw / 2, 8, text=texto,
                             fill=T.AMBER2, font=fonte)


# ------------------------------------------------------------- barra fina
class Bar(tk.Canvas):
    def __init__(self, master, height=6, color=None, bg=None):
        color = color or T.AMBER
        bg = bg or master.cget("bg")
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, height=height, width=10)
        self.color = color
        self.t = 0.0
        self._alvo = 0.0
        self._anim = None
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, t):
        t = max(0.0, min(1.0, t))
        if abs(t - self.t) < 0.0005:
            return
        self._alvo = t
        if self._anim is None:
            self._passo()

    def _passo(self):
        """Tween com easing: o valor persegue o alvo em vez de saltar."""
        self._anim = None
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        diff = self._alvo - self.t
        if abs(diff) < 0.006:
            self.t = self._alvo
        else:
            self.t += diff * 0.3
            self._anim = self.after(16, self._passo)
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 6:
            return
        T.round_rect(self, 0, 0, w, h, h / 2, fill=T.PANEL2, outline="")
        if self.t > 0.01:
            x = max(h, w * self.t)
            T.round_rect(self, 0, 0, x, h, h / 2, fill=self.color, outline="")
            if self.t < 0.995:
                cy = h / 2.0
                r = h / 2.0 + 0.5
                self.create_oval(x - r, cy - r, x + r, cy + r,
                                 fill=T.mix(self.color, "#ffffff", 0.72), outline="")


# ------------------------------------------------------------ combo cidade
class ComboButton(tk.Canvas):
    def __init__(self, master, text="", command=None, bg=None, height=42,
                 placeholder="Escolher cidade"):
        bg = bg or master.cget("bg")
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, height=height, width=10)
        self._text = text or ""
        self._sub = ""
        self._placeholder = placeholder
        self.command = command
        self._hover = False
        self._ht = 0.0           # brilho do hover animado
        self._hanim = None
        self._focus = False
        self.configure(cursor="hand2", takefocus=1)
        self.bind("<Button-1>", lambda e: self._invoke())
        self.bind("<Enter>", lambda e: self._h(True))
        self.bind("<Leave>", lambda e: self._h(False))
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<FocusIn>", lambda e: self._focar(True))
        self.bind("<FocusOut>", lambda e: self._focar(False))
        self.bind("<Return>", lambda e: self._invoke())
        self.bind("<space>", lambda e: self._invoke())

    def _h(self, v):
        self._hover = v
        alvo = 1.0 if v else 0.0
        if self._hanim is not None:
            try:
                self.after_cancel(self._hanim)
            except tk.TclError:
                pass
            self._hanim = None

        def passo():
            self._hanim = None
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            diff = alvo - self._ht
            if abs(diff) < 0.03:
                self._ht = alvo
            else:
                self._ht += diff * 0.38
                self._hanim = self.after(16, passo)
            self._draw()

        passo()

    def _focar(self, valor):
        self._focus = bool(valor)
        self._draw()

    def _invoke(self):
        if self.command:
            self.command()
        return "break"

    def set(self, text, sub=""):
        self._text = str(text or "")
        self._sub = str(sub or "")
        self._draw()

    @staticmethod
    def _truncar(texto, fonte, largura):
        """Corta com "…" quando o nome não cabe na largura disponivel."""
        if T.measure(fonte, texto) <= largura:
            return texto
        corte = texto
        while corte and T.measure(fonte, corte + "…") > largura:
            corte = corte[:-1]
        return (corte.rstrip() + "…") if corte else "…"

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 10:
            return
        fill = T.mix(T.PANEL2, "#ffffff", 0.03 + 0.035 * self._ht)
        border = T.mix(T.LINE2, T.mix(T.AMBER, T.PANEL, 0.5), self._ht)
        T.round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, 11, fill=fill, outline=border)
        if self._focus:
            T.round_rect(self, 1.5, 1.5, w - 1.5, h - 1.5, 10,
                         fill="", outline=T.AMBER2, width=1)
        f_valor = T.font(10.5, "bold")
        f_sub = T.font(8, "bold")
        # O espaco a direita (44 px) e reservado a seta; o nome e encurtado
        # antes de chegar la, em vez de ficar escondido debaixo do glifo.
        maxw = max(24, w - 44)
        valor = self._text.strip()
        texto = self._truncar(valor or self._placeholder, f_valor, maxw)
        sub = self._truncar(self._sub.strip(), f_sub, maxw) if self._sub.strip() else ""
        if sub:
            self.create_text(14, h / 2 - 7, text=sub, anchor="w", fill=T.DIM, font=f_sub)
            self.create_text(14, h / 2 + 7, text=texto, anchor="w", fill=T.TXT, font=f_valor)
        else:
            self.create_text(14, h / 2, text=texto, anchor="w",
                             fill=T.DIM if not valor else T.TXT, font=f_valor)
        # Seta "▾" desenhada, sempre visivel e independente da fonte do texto.
        self.create_text(w - 16, h / 2, text="\u25be", fill=T.MUTED if self._ht > 0.4 else T.DIM,
                         font=T.font(9, "bold"))


# ---------------------------------------------------------------- toast
class Toast(tk.Toplevel):
    """Aviso flutuante com entrada suave (fade + deslize) e saída discreta."""

    _current = None
    MAX_W = 320                # largura maxima do aviso, ja com padding

    def __init__(self, master, text, kind="ok"):
        super().__init__(master)
        prev = Toast._current
        Toast._current = self
        if prev is not None:
            # Destruir outro Toplevel aqui dentro (a chamada vem de um callback
            # do Tk) rebenta o processo neste Tk 9/Windows. Esconder o aviso
            # antigo e destrui-lo sempre no idle evita a reentrada.
            try:
                prev.withdraw()
                prev.after_idle(prev.destroy)
            except Exception:
                pass
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=T.PANEL)
        accent, glifo = {
            "ok": (T.GREEN, "\u2713"),
            "err": (T.RED, "\u2715"),
            "info": (T.CYAN, "i"),
        }.get(kind, (T.CYAN, "i"))
        f = T.font(9.5, "bold")
        linhas = self._wrap(text, f, self.MAX_W - 52)
        larg = max(T.measure(f, linha) for linha in linhas)
        self._tw = int(min(self.MAX_W, max(140, larg + 52)))
        lh = max(14, T.linespace(f))
        self._th = int(max(44, 20 + lh * len(linhas)))
        c = tk.Canvas(self, bg=T.PANEL, highlightthickness=0, width=self._tw, height=self._th)
        c.pack()
        T.round_rect(c, 1, 1, self._tw - 1, self._th - 1, 12, fill=T.PANEL2, outline=T.LINE2)
        cy = self._th / 2
        c.create_oval(13, cy - 9, 31, cy + 9, fill=accent, outline="")
        c.create_text(22, cy, text=glifo, fill=T.ON_ACCENT, font=T.font(9, "bold"))
        c.create_text(40, cy, text="\n".join(linhas), anchor="w", fill=T.TXT, font=f)
        self._x = int(master.winfo_rootx() + (master.winfo_width() - self._tw) // 2)
        self._y = int(master.winfo_rooty() + master.winfo_height() - 96)
        self._after = None
        self.bind("<Destroy>", self._on_destroy)
        try:
            self.attributes("-alpha", 0.0)
        except Exception:
            pass
        self._slide(0)

    @staticmethod
    def _wrap(texto, fonte, largura):
        """Quebra o aviso por palavras; palavras coladas são cortadas."""
        largura = max(60, largura)
        linhas = []
        for paragrafo in str(texto).splitlines() or [""]:
            atual = ""
            for palavra in paragrafo.split():
                teste = (atual + " " + palavra).strip()
                if atual and T.measure(fonte, teste) > largura:
                    linhas.append(atual)
                    atual = ""
                if not atual and T.measure(fonte, palavra) > largura:
                    resto = palavra
                    while resto:
                        n = len(resto)
                        while n > 1 and T.measure(fonte, resto[:n]) > largura:
                            n -= 1
                        linhas.append(resto[:n])
                        resto = resto[n:]
                else:
                    atual = teste
            if atual or not linhas:
                linhas.append(atual)
        return linhas or [""]

    def _later(self, ms, fn):
        self._cancel_after()
        try:
            self._after = self.after(ms, self._run, fn)
        except tk.TclError:
            self._after = None

    def _run(self, fn):
        self._after = None
        try:
            if not self.winfo_exists():
                return
            fn()
        except tk.TclError:
            pass

    def _cancel_after(self):
        if self._after is not None:
            try:
                self.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None

    def _on_destroy(self, event):
        if event.widget is self:
            self._cancel_after()
            if Toast._current is self:
                Toast._current = None

    def _slide(self, step):
        try:
            a = min(1.0, (step + 1) / 7.0)
            self.attributes("-alpha", a * a * (3 - 2 * a))
            y = int(self._y + 12 * (1 - a))
            self.geometry(f"{self._tw}x{self._th}+{self._x}+{y}")
            if step < 6:
                self._later(16, lambda: self._slide(step + 1))
            else:
                self._later(2000, self._leave)
        except tk.TclError:
            pass

    def _leave(self, step=0):
        try:
            a = max(0.0, 1.0 - (step + 1) / 6.0)
            self.attributes("-alpha", a)
            if step < 5:
                self._later(20, lambda: self._leave(step + 1))
            else:
                self.destroy()
        except tk.TclError:
            pass


# ------------------------------------------------------------ escolha

# ------------------------------------------------------------ escolha
class ChoiceDialog(tk.Toplevel):
    """Lista de opcoes pesquisavel, com teclado e cartoes em vez de linhas.

    Cada opcao e um dicionario com ``key``/``name`` e, opcionalmente, ``sub``
    (linha de baixo), ``meta`` (texto a direita), ``group`` (cabecalho de
    seccao) e ``swatch`` (tres cores, para a miniatura de tema).

    O teclado funciona sempre: escreve para filtrar, setas para andar,
    Enter para escolher, Esc para fechar.
    """

    def __init__(self, master, title, options, subtitle=None, current=None, on_pick=None,
                 width=640, height=620, multi=False, on_apply=None,
                 search_hint="Escreve para procurar", empty_text="Nada encontrado."):
        super().__init__(master)
        # Borda do cartao: 1 px de T.LINE2 separa o dialogo do ecra por tras.
        self.configure(bg=T.BG, highlightthickness=1, highlightbackground=T.LINE2,
                       highlightcolor=T.LINE2)
        self.transient(master)
        self.title(title)
        self.on_pick = on_pick
        self.on_apply = on_apply
        self.options = list(options)
        self.current = current
        self.multi = multi
        self.empty_text = empty_text
        self._rows = []          # linhas selecionaveis, na ordem do ecra
        self._hi = -1            # linha em foco pelo teclado
        self._empty_row = None
        self._grupos = []        # cabecalhos de grupo, para nao acumularem
        self._geracao = 0        # invalida lotes de render antigos
        self._lote_id = None
        self._fila = []
        self._fila_i = 0
        self._parent = None
        if multi:
            if isinstance(current, (list, tuple, set)):
                self.selected = [k for k in current]
            elif current is None:
                self.selected = []
            else:
                self.selected = [current]
        else:
            self.selected = []

        mw, mh = master.winfo_width(), master.winfo_height()
        x = master.winfo_rootx() + max(10, (mw - width) // 2)
        y = master.winfo_rooty() + max(10, (mh - height) // 2)
        self.geometry("%dx%d+%d+%d" % (width, height, max(4, x), max(4, y)))
        self.minsize(460, 380)

        # ---- cabecalho
        head = tk.Frame(self, bg=T.BG)
        head.pack(fill="x", padx=22, pady=(18, 0))
        tk.Label(head, text=title, bg=T.BG, fg=T.TXT,
                 font=T.font(16, "bold")).pack(side="left")
        self.total = tk.Label(head, text="", bg=T.mix(T.BG, T.AMBER, 0.14), fg=T.AMBER2,
                              font=T.mono_font(8.5, "bold"), padx=9, pady=3)
        self.total.pack(side="right")
        tk.Label(self, text=subtitle or search_hint, bg=T.BG, fg=T.MUTED,
                 font=T.font(8.8), anchor="w").pack(fill="x", padx=22, pady=(3, 0))

        # ---- procura
        search = tk.Frame(self, bg=T.PANEL2, highlightthickness=1,
                          highlightbackground=T.LINE2)
        search.pack(fill="x", padx=22, pady=(12, 8))
        tk.Label(search, text="\u2315", bg=T.PANEL2, fg=T.DIM,
                 font=T.font(12)).pack(side="left", padx=(10, 4))
        self.entry = tk.Entry(search, bg=T.PANEL2, fg=T.TXT, insertbackground=T.TXT,
                              relief="flat", font=T.font(10.5), highlightthickness=0)
        self.entry.pack(side="left", fill="x", expand=True, ipady=8)
        self._ph = tk.Label(search, text=search_hint, bg=T.PANEL2, fg=T.DIM,
                            font=T.font(10.5))
        self._ph.place(in_=self.entry, x=2, rely=0.5, anchor="w")
        self.clear_btn = tk.Label(search, text="\u2715", bg=T.PANEL2, fg=T.DIM,
                                  font=T.font(9, "bold"), cursor="hand2", padx=10)
        self.clear_btn.bind("<Button-1>", lambda e: self._clear_text())
        self.clear_btn.pack(side="right")
        self.count = tk.Label(search, text="", bg=T.PANEL2, fg=T.DIM,
                              font=T.mono_font(8))
        self.count.pack(side="right", padx=(0, 6))

        self.entry.bind("<KeyRelease>", self._on_key)
        self.entry.bind("<FocusIn>", lambda e: self._ph.place_forget())
        self.entry.bind("<FocusOut>", lambda e: self._ph.place(in_=self.entry, x=2, rely=0.5, anchor="w")
                        if not self.entry.get() else None)

        # ---- lista dentro de um cartao com borda de 1 px
        lista_card = tk.Frame(self, bg=T.LINE)
        lista_card.pack(fill="both", expand=True, padx=22, pady=(0, 2))
        self.list = ScrollFrame(lista_card, bg=T.BG)
        self.list.pack(fill="both", expand=True, padx=1, pady=1)

        # ---- rodape
        foot = tk.Frame(self, bg=T.BG)
        foot.pack(fill="x", padx=22, pady=(10, 16))
        self.foot_lbl = tk.Label(foot, text="", bg=T.BG, fg=T.DIM, font=T.font(8.4))
        self.foot_lbl.pack(side="left")
        self.btn_go = RBtn(foot, text="Aplicar" if multi else "Escolher",
                           command=self._apply, height=32, radius=10,
                           fill=T.AMBER, hover=T.AMBER2, fg=T.ON_ACCENT,
                           font=T.font(9, "bold"), padx=16, bg=T.BG)
        self.btn_go.pack(side="right")
        if multi:
            RBtn(foot, text="Limpar", command=self._limpar, height=32, radius=10,
                 fill=T.mix(T.BG, "#ffffff", 0.05), hover=T.RAISE, fg=T.MUTED,
                 font=T.font(8.6, "bold"), padx=12, bg=T.BG).pack(side="right", padx=(0, 8))
        RBtn(foot, text="Fechar", command=self._fechar, height=32, radius=10,
             fill=T.mix(T.BG, "#ffffff", 0.04), hover=T.RAISE, fg=T.MUTED,
             font=T.font(8.6, "bold"), padx=12, bg=T.BG).pack(side="right", padx=(0, 8))

        self.bind("<Escape>", lambda e: self._fechar())
        self.bind("<Down>", lambda e: self._mover(1))
        self.bind("<Up>", lambda e: self._mover(-1))
        self.bind("<Prior>", lambda e: self._mover(-6))
        self.bind("<Next>", lambda e: self._mover(6))
        self.bind("<Return>", lambda e: self._enter())
        self.bind("<KP_Enter>", lambda e: self._enter())

        self._render(self.options)
        self.entry.focus_set()
        # Sem grab de proposito: neste Tk/Windows um grab no Toplevel
        # rebenta o processo (access violation) quando a janela e destruida
        # logo a seguir a escolha. A modalidade vem de transient + foco, e a
        # janela principal continua a responder enquanto a lista esta aberta.
        self.bind("<Destroy>", self._ao_destruir, add="+")

    # ------------------------------------------------------------ janela
    def _ao_destruir(self, evento):
        if evento.widget is not self:
            return
        self._cancelar_lote()
        # Callbacks pendentes de fecho: se o Toplevel for destruido por fora
        # (fecho da janela principal, testes) tem de sair da fila do Tk, senao
        # correm contra um interprete morto -- "invalid command name" e, no Tk 9
        # do Windows, access violation.
        for attr in ("_desmonte_id", "_apagar_id"):
            ident = getattr(self, attr, None)
            if ident is not None:
                try:
                    self.after_cancel(ident)
                except tk.TclError:
                    pass
                setattr(self, attr, None)
        try:
            if self.grab_current() is self:
                self.grab_release()
        except tk.TclError:
            pass

    def _fechar(self):
        """Retira a janela já e destroi no ciclo seguinte do Tk.

        Destruir o Toplevel a meio de um callback (por exemplo, logo após o
        clique numa linha) faz o Tk 9 rebentar com access violation no
        Windows. Escondê-lo aqui e deixar o destroy para o idle mantem o
        utilizador a ver a janela desaparecer e o processo inteiro.
        """
        if getattr(self, "_a_fechar", False):
            return
        self._a_fechar = True
        try:
            self.withdraw()
        except tk.TclError:
            pass
        try:
            self._desmonte_id = self.after_idle(self._destruir)
        except tk.TclError:
            self._destruir()

    # Linhas apagadas por ciclo ao fechar. Destruir as 236 cidades de uma so
    # vez custava ~1 s de event loop parado: a janela desaparecia, mas o ecra
    # ficava congelado. Em lotes a janela ja nao esta a vista e o Tk respira.
    APAGAR = 14

    def _destruir(self):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        pendentes = [r["frame"] for r in self._rows]
        self._rows = []
        pendentes.extend(self._grupos)
        self._grupos = []
        self._fila = []
        self._fila_i = 0
        self._apagar(pendentes)

    def _apagar(self, pendentes):
        # Listas grandes (as 236 cidades) demoram ~0,8 s a destruir todas as
        # linhas. Em lotes de 14 o event loop ainda levava ~100 ms por lote;
        # a 3 linhas cada 7 ms o trabalho fica invisivel e o Tk respira.
        grande = len(pendentes) > 80
        lote = 3 if grande else self.APAGAR
        for widget in pendentes[:lote]:
            try:
                widget.destroy()
            except tk.TclError:
                pass
        del pendentes[:lote]
        if pendentes:
            try:
                self._apagar_id = self.after(7 if grande else 1,
                                             lambda: self._apagar(pendentes))
            except tk.TclError:
                pass
            return
        self._apagar_id = None
        try:
            self.destroy()
        except tk.TclError:
            pass

    # ------------------------------------------------------------- procura
    @staticmethod
    def _norm(text):
        import unicodedata
        text = unicodedata.normalize("NFKD", str(text))
        return "".join(c for c in text if not unicodedata.combining(c)).casefold()

    def _on_key(self, event):
        if event.keysym in ("Up", "Down", "Return", "KP_Enter", "Escape", "Prior", "Next"):
            return
        self._filter(self.entry.get())

    def _clear_text(self):
        self.entry.delete(0, "end")
        self._ph.place(in_=self.entry, x=2, rely=0.5, anchor="w")
        self._filter("")
        self.entry.focus_set()

    def _filter(self, text):
        needle = self._norm(text).strip()
        if not needle:
            self._render(self.options)
            return
        keep = [o for o in self.options
                if needle in self._norm(o.get("name", ""))
                or needle in self._norm(o.get("sub", ""))
                or needle in self._norm(o.get("meta", ""))
                or needle in self._norm(o.get("group", ""))]
        self._render(keep)

    # --------------------------------------------------------------- lista
    # Linhas construidas por ciclo do Tk. As 238 cidades de uma vez custavam
    # ~1 s de event loop parado (o seletor parecia abrir "em câmara lenta" e os
    # temas claros ainda pagavam a repintura toda); em lotes pequenos a lista
    # aparece preenchida a vista e o Tk respira entre eles.
    LOTE = 9

    def _render(self, options):
        self._geracao += 1
        geracao = self._geracao
        self._cancelar_lote()
        for row in self._rows:
            row["frame"].destroy()
        self._rows = []
        for rotulo in self._grupos:
            rotulo.destroy()
        self._grupos = []
        self._hi = -1
        if self._empty_row is not None:
            self._empty_row.destroy()
            self._empty_row = None

        self._parent = self.list.inner
        self._fila = []
        grupo_atual = object()
        for opt in options:
            grupo = opt.get("group")
            if grupo and grupo != grupo_atual:
                self._fila.append(("grupo", str(grupo).upper()))
                grupo_atual = grupo
            self._fila.append(("opt", opt))
        self._fila_i = 0

        if not options:
            self._empty_row = tk.Label(self._parent, text=self.empty_text, bg=T.BG, fg=T.DIM,
                                       font=T.font(9.5))
            self._empty_row.pack(pady=26)

        if self.multi:
            self.count.configure(text="%d de %d selecionadas" % (len(self.selected), len(self.options)))
        else:
            self.count.configure(text="%d de %d opções" % (len(options), len(self.options)))
        self.total.configure(text="%d" % len(self.options))
        self._update_foot()
        self._pintar_lote(geracao)

    def _cancelar_lote(self):
        if self._lote_id is None:
            return
        try:
            self.after_cancel(self._lote_id)
        except tk.TclError:
            pass
        self._lote_id = None

    def _pintar_lote(self, geracao):
        self._lote_id = None
        if geracao != self._geracao:
            return
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        # Nas listas longas enche-se a parte visivel de uma vez e depois
        # cresce-se em lotes pequenos: a primeira dezena de cidades aparece
        # logo e as restantes entram sem um bloqueio de 100 ms no meio.
        grande = len(self._fila) > 60
        if grande:
            lote = 7 if self._fila_i == 0 else 3
        else:
            lote = self.LOTE
        fim = min(len(self._fila), self._fila_i + lote)
        while self._fila_i < fim:
            tipo, dado = self._fila[self._fila_i]
            self._fila_i += 1
            if tipo == "grupo":
                rotulo = tk.Label(self._parent, text=dado, bg=T.BG, fg=T.DIM,
                                  font=T.font(7.4, "bold"), anchor="w")
                rotulo.pack(fill="x", padx=6, pady=(14, 8))
                self._grupos.append(rotulo)
            else:
                row = self._row(self._parent, dado)
                row.pack(fill="x", pady=(0, 3))
                self._rows.append({"frame": row, "opt": dado})
        if self._fila_i >= len(self._fila):
            if self._rows and self._hi < 0:
                alvo = 0
                if not self.multi and self.current is not None:
                    for i, r in enumerate(self._rows):
                        if r["opt"].get("key") == self.current:
                            alvo = i
                            break
                self._highlight(alvo, scroll=True)
            return
        try:
            self._lote_id = self.after(6 if grande else 1,
                                       lambda: self._pintar_lote(geracao))
        except tk.TclError:
            self._lote_id = None

    def _row(self, parent, opt):
        chave = opt.get("key")
        escolhida = (chave in self.selected) if self.multi else (chave == self.current)
        base = T.mix(T.PANEL, T.AMBER, 0.10) if escolhida else T.PANEL
        row = tk.Frame(parent, bg=base, highlightthickness=1,
                       highlightbackground=T.mix(T.PANEL, T.AMBER, 0.5) if escolhida else T.LINE,
                       cursor="hand2")
        barra = tk.Frame(row, bg=T.AMBER if escolhida else base, width=3)
        barra.pack(side="left", fill="y")
        corpo = tk.Frame(row, bg=base)
        corpo.pack(side="left", fill="both", expand=True, padx=12, pady=8)

        topo = tk.Frame(corpo, bg=base)
        topo.pack(fill="x")
        extra = None
        if self.multi and escolhida:
            extra = tk.Label(topo, text=str(self.selected.index(chave) + 1), bg=T.AMBER,
                             fg=T.ON_ACCENT, font=T.mono_font(8, "bold"), width=2, pady=1)
            extra.pack(side="left", padx=(0, 8))
        swatch = opt.get("swatch")
        if swatch:
            for cor in swatch[:3]:
                ponto = tk.Canvas(topo, width=13, height=13, bg=base, highlightthickness=0, bd=0)
                ponto.pack(side="left", padx=(0, 3))
                ponto.create_oval(1, 1, 12, 12, fill=cor, outline=T.mix(cor, T.BG, 0.45))
            tk.Frame(topo, bg=base, width=8).pack(side="left")
        nome = tk.Label(topo, text=opt.get("name", ""), bg=base, fg=T.TXT,
                        font=T.font(10.5, "bold"), anchor="w")
        nome.pack(side="left")
        meta = tk.Label(topo, text=opt.get("meta", ""), bg=base,
                        fg=opt.get("meta_fg") or T.AMBER2,
                        font=T.mono_font(9, "bold"), anchor="e")
        meta.pack(side="right")
        pecas = [row, corpo, topo, nome, meta, barra]
        sub_txt = opt.get("sub", "")
        if sub_txt:
            sub = tk.Label(corpo, text=sub_txt, bg=base, fg=T.MUTED,
                           font=T.font(8.4), anchor="w", justify="left")
            sub.pack(fill="x", pady=(2, 0))
            pecas.append(sub)
        if extra is not None:
            pecas.append(extra)
        self._ligar(pecas, opt, row)
        return row

    def _ligar(self, pecas, opt, row):
        def entrar(_e=None):
            i = self._index_of(row)
            if i >= 0:
                self._highlight(i)

        for w in pecas:
            w.bind("<Enter>", entrar)
            w.bind("<Button-1>", lambda e: self._pick(opt.get("key")))
            if isinstance(w, tk.Label):
                w.configure(cursor="hand2")

    def _index_of(self, row):
        for i, r in enumerate(self._rows):
            if r["frame"] is row:
                return i
        return -1

    def _pintar(self, frame, cor):
        try:
            frame.configure(bg=cor)
        except tk.TclError:
            return
        try:
            filhos = frame.winfo_children()
        except tk.TclError:
            return
        for w in filhos:
            if isinstance(w, tk.Canvas):
                continue
            self._pintar(w, cor)

    def _highlight(self, i, scroll=False):
        if not self._rows:
            return
        i = max(0, min(len(self._rows) - 1, i))
        self._hi = i
        for n, r in enumerate(self._rows):
            chave = r["opt"].get("key")
            escolhida = (chave in self.selected) if self.multi else (chave == self.current)
            if n == i:
                cor = T.mix(T.PANEL, T.AMBER, 0.16)
            elif escolhida:
                cor = T.mix(T.PANEL, T.AMBER, 0.10)
            else:
                cor = T.PANEL
            if r.get("cor") != cor:      # so repinta quem muda de cor
                r["cor"] = cor
                self._pintar(r["frame"], cor)
        if scroll:
            self._scroll_to(self._rows[i]["frame"])

    def _scroll_to(self, row):
        """Leva a linha realcada a view, sem gelar a interface.

        O update_idletasks() que estava aqui corria TODAS as tarefas pendentes
        do Tk -- os lotes de linhas, a rede, o que houvesse -- e a abertura do
        dialogo gelava a janela 2 a 5 s. O after_idle devolve a leitura da
        geometria para um momento de folga do event loop, sem obrigar ninguem
        a sincronizar o mundo inteiro.
        """
        try:
            self.after_idle(self._scroll_agora, row)
        except tk.TclError:
            pass

    def _scroll_agora(self, row):
        try:
            if not self.winfo_exists():
                return
            total = max(1, self.list.inner.winfo_reqheight())
            vista = max(1, self.list.canvas.winfo_height())
            topo = self.list.canvas.canvasy(0)
            y = row.winfo_y()
            h = row.winfo_height() or 54
            if y < topo:
                self.list.canvas.yview_moveto(y / total)
            elif y + h > topo + vista:
                self.list.canvas.yview_moveto(max(0.0, (y + h - vista) / total))
        except tk.TclError:
            pass

    def _mover(self, passo):
        if not self._rows:
            return "break"
        self._highlight(self._hi + passo, scroll=True)
        return "break"

    def _enter(self):
        if 0 <= self._hi < len(self._rows):
            self._pick(self._rows[self._hi]["opt"].get("key"))
        elif self._rows:
            self._pick(self._rows[0]["opt"].get("key"))
        return "break"

    def _update_foot(self):
        if self.multi:
            n = len(self.selected)
            self.foot_lbl.configure(
                text=("%d escolhida(s) · a ordem de seleção é a ordem da rota" % n) if n
                else "Clica ou usa ↓ e Enter para marcar paragens",
                fg=T.CYAN if n else T.DIM)
        else:
            self.foot_lbl.configure(text="↑ ↓ para navegar · Enter escolhe · Esc fecha", fg=T.DIM)

    # ------------------------------------------------------------- escolher
    def _visible_options(self):
        return [r["opt"] for r in self._rows]

    def _pick(self, key):
        if key is None:
            return
        if self.multi:
            if key in self.selected:
                self.selected.remove(key)
            else:
                self.selected.append(key)
            self._render(self._visible_options() or self.options)
            self._update_foot()
            return
        cb = self.on_pick
        self._fechar()
        if cb:
            cb(key)

    def _limpar(self):
        self.selected = []
        self._render(self._visible_options() or self.options)
        self._update_foot()

    def _apply(self):
        if self.multi:
            cb = self.on_apply or self.on_pick
            conhecidas = {opt.get("key") for opt in self.options}
            escolhidas = [k for k in self.selected if k in conhecidas]
            self._fechar()
            if cb:
                cb(escolhidas)
            return
        chave = self.current
        if 0 <= self._hi < len(self._rows):
            chave = self._rows[self._hi]["opt"].get("key")
        cb = self.on_pick
        self._fechar()
        if cb and chave is not None:
            cb(chave)
