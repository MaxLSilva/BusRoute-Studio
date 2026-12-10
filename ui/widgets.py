"""Widgets desenhados para o tema escuro (sem ttk)."""
from __future__ import annotations

import tkinter as tk

from . import theme as T


class ScrollFrame(tk.Frame):
    """Frame com barra de scroll so quando o conteudo nao cabe."""

    def __init__(self, master, bg=None, width=8, height=None):
        bg = bg or master.cget("bg")
        super().__init__(master, bg=bg)
        self._bg = bg
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, width=width)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.bar = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, width=5)
        self.bar.pack(side="right", fill="y")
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
            return                       # cabe: sem barra
        first, last = self.canvas.yview()
        y0, y1 = first * view + 2, last * view - 2
        if y1 - y0 < 18:
            y1 = y0 + 18
        self.bar.create_rectangle(1, y0, 4, y1, fill=T.mix(self._bg, "#ffffff", 0.22), outline="")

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
        w = width or (T.measure(self._font, text) + padx * 2 + (18 if anchor_icon else 0))
        self._base_w = w
        self.configure(width=w, height=height)
        self.bind("<Enter>", lambda e: self._set("hover"))
        self.bind("<Leave>", lambda e: self._set("normal"))
        self.bind("<Button-1>", lambda e: self._set("press"))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Configure>", lambda e: self._draw())
        self.configure(cursor="hand2")
        self._draw()

    def _set(self, st):
        self._state_ = st
        self._target = 1.0 if st == "hover" else 0.0
        self._animar()

    def _animar(self):
        """Leva o brilho do hover de onde esta ate ao alvo em passos suaves.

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
            fill = T.mix(self._fill, T.PANEL, 0.62)
        elif self._state_ == "press":
            fill = T.darken(self._fill, 0.14)
        else:
            fill = T.mix(self._fill, self._hover, self._t)
        r = min(self._radius, h // 2)
        if self._border:
            T.round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, r, fill=self._border, outline="")
            T.round_rect(self, 1.5, 1.5, w - 1.5, h - 1.5, r - 1, fill=fill, outline="")
        else:
            T.round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, r, fill=fill, outline="")
        # brilho superior
        T.round_rect(self, 1.5, 1.2, w - 1.5, h * 0.52, r - 1,
                     fill=T.lighten(fill, 0.06), outline="")
        T.round_rect(self, 1.5, h * 0.5, w - 1.5, h - 1.5, r - 1, fill=fill, outline="")
        fg = self._fg if self._enabled else T.mix(self._fg, fill, 0.55)
        self.create_text(w / 2, h / 2 + 0.5, text=self._text, fill=fg, font=self._font)


class Pill(RBtn):
    def __init__(self, master, *a, **kw):
        kw.setdefault("height", 34)
        kw.setdefault("radius", 17)
        kw.setdefault("font", T.font(9.5, "bold"))
        kw.setdefault("padx", 14)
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
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, height=height, width=10)
        self.options = options  # [(key, label)]
        self.value = value or options[0][0]
        self.command = command
        self.enabled = True
        self._font = font or T.font(9.5, "bold")
        self._pos = float(self._indice(self.value))   # thumb em unidades de segmento
        self._anim = None
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Button-1>", self._click)
        self.configure(cursor="hand2")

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
        """Tranca o controlo (as cargas pesadas nao encadeiam, por exemplo)."""
        self.enabled = bool(enabled)
        try:
            self.configure(cursor="hand2" if self.enabled else "arrow")
        except tk.TclError:
            return
        self._draw()

    def _click(self, e):
        if not self.enabled:
            return
        n = len(self.options)
        w = self.winfo_width()
        idx = min(n - 1, int(e.x / (w / n)))
        key = self.options[idx][0]
        if key != self.value:
            self.set(key, notify=True)

    def _animar(self, idx):
        """Desliza o realce do segmento activo ate ao escolhido."""
        alvo = float(idx)
        if self._anim is not None:
            try:
                self.after_cancel(self._anim)
            except tk.TclError:
                pass
            self._anim = None

        def passo():
            self._anim = None
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            diff = alvo - self._pos
            if abs(diff) < 0.02:
                self._pos = alvo
            else:
                self._pos += diff * 0.35
                self._anim = self.after(16, passo)
            self._draw()

        passo()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 10:
            return
        T.round_rect(self, 0, 0, w, h, 11, fill=T.PANEL2, outline=T.LINE)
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
        self.configure(cursor="hand2")
        self.bind("<Button-1>", self._toggle)
        self._draw()

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        try:
            self.configure(cursor="hand2" if self.enabled else "arrow")
        except tk.TclError:
            return
        self._draw()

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
        cx = self._kp
        knob = T.AMBER if on else T.DIM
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
        self.configure(cursor="hand2")
        self.bind("<Button-1>", self._drag)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<Configure>", lambda e: self._draw())

    def _drag(self, e):
        w = self.winfo_width()
        pad = 8
        t = max(0.0, min(1.0, (e.x - pad) / max(1, w - pad * 2)))
        self.value = self.from_ + t * (self.to - self.from_)
        self._draw()
        if self.command:
            self.command(self.value)

    def set(self, value):
        self.value = value
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        if w < 10:
            return
        pad = 8
        y = self.winfo_height() / 2
        t = (self.value - self.from_) / max(1e-6, (self.to - self.from_))
        x = pad + t * (w - pad * 2)
        T.round_rect(self, pad, y - 2.5, w - pad, y + 2.5, 2.5, fill=T.PANEL2, outline="")
        T.round_rect(self, pad, y - 2.5, max(pad + 5, x), y + 2.5, 2.5, fill=T.AMBER, outline="")
        self.create_oval(x - 6.5, y - 6.5, x + 6.5, y + 6.5, fill="#ffffff", outline=T.AMBER, width=2)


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
    def __init__(self, master, text="Selecionar", command=None, bg=None, height=42):
        bg = bg or master.cget("bg")
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, height=height, width=10)
        self._text = text
        self._sub = ""
        self.command = command
        self._hover = False
        self._ht = 0.0           # brilho do hover animado
        self._hanim = None
        self.configure(cursor="hand2")
        self.bind("<Button-1>", lambda e: self.command and self.command())
        self.bind("<Enter>", lambda e: self._h(True))
        self.bind("<Leave>", lambda e: self._h(False))
        self.bind("<Configure>", lambda e: self._draw())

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

    def set(self, text, sub=""):
        self._text, self._sub = text, sub
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 10:
            return
        fill = T.mix(T.PANEL2, "#ffffff", 0.03 + 0.035 * self._ht)
        border = T.mix(T.LINE2, T.mix(T.AMBER, T.PANEL, 0.5), self._ht)
        T.round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, 11, fill=fill, outline=border)
        if self._sub:
            self.create_text(14, h / 2 - 7, text=self._sub, anchor="w", fill=T.DIM, font=T.font(8, "bold"))
            self.create_text(14, h / 2 + 7, text=self._text, anchor="w", fill=T.TXT, font=T.font(10.5, "bold"))
        else:
            self.create_text(14, h / 2, text=self._text, anchor="w", fill=T.TXT, font=T.font(10.5, "bold"))
        x = w - 18
        y = h / 2
        self.create_line(x - 4, y - 2, x, y + 2, x + 4, y - 2, fill=T.DIM, width=1.6,
                         capstyle="round", joinstyle="round")


# ---------------------------------------------------------------- toast
class Toast(tk.Toplevel):
    """Aviso flutuante com entrada suave (fade + deslize) e saida discreta."""

    _current = None

    def __init__(self, master, text, kind="ok"):
        super().__init__(master)
        prev = Toast._current
        Toast._current = self
        if prev is not None:
            # Destruir outro Toplevel aqui dentro (a chamada vem de um callback
            # do Tk) rebenta o processo neste Tk 9/Windows. Esconder o aviso
            # antigo e destrui-lo no ciclo seguinte evita a reentrada.
            try:
                prev.withdraw()
                prev.after(400, prev.destroy)
            except Exception:
                pass
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=T.PANEL)
        accent = {"ok": T.GREEN, "err": T.RED, "info": T.CYAN}.get(kind, T.CYAN)
        f = T.font(9.5, "bold")
        w = T.measure(f, text) + 46
        self._tw, self._th = int(w), 44
        c = tk.Canvas(self, bg=T.PANEL, highlightthickness=0, width=self._tw, height=self._th)
        c.pack()
        T.round_rect(c, 1, 1, self._tw - 1, self._th - 1, 12, fill=T.PANEL2, outline=T.LINE2)
        c.create_oval(15, 19, 25, 29, fill=accent, outline="")
        c.create_text(36, 22, text=text, anchor="w", fill=T.TXT, font=f)
        self._x = int(master.winfo_rootx() + (master.winfo_width() - self._tw) // 2)
        self._y = int(master.winfo_rooty() + master.winfo_height() - 96)
        self._after = None
        self.bind("<Destroy>", self._on_destroy)
        try:
            self.attributes("-alpha", 0.0)
        except Exception:
            pass
        self._slide(0)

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
        self.configure(bg=T.BG)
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

        # ---- lista
        self.list = ScrollFrame(self, bg=T.BG)
        self.list.pack(fill="both", expand=True, padx=20)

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
        # Sem grab_set de proposito: neste Tk/Windows um grab no Toplevel
        # rebenta o processo (access violation) quando a janela e destruida
        # logo a seguir a escolha. A modalidade vem de transient + foco, e a
        # janela principal continua a responder enquanto a lista esta aberta.
        self.bind("<Destroy>", self._ao_destruir, add="+")

    # ------------------------------------------------------------ janela
    def _ao_destruir(self, evento):
        if evento.widget is not self:
            return
        try:
            if self.grab_current() is self:
                self.grab_release()
        except tk.TclError:
            pass

    def _fechar(self):
        """Retira a janela ja e destroi no ciclo seguinte do Tk.

        Destruir o Toplevel a meio de um callback (por exemplo, logo apos o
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
            self.after_idle(self._destruir)
        except tk.TclError:
            self._destruir()

    def _destruir(self):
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
    def _render(self, options):
        for row in self._rows:
            row["frame"].destroy()
        self._rows = []
        self._hi = -1
        if self._empty_row is not None:
            self._empty_row.destroy()
            self._empty_row = None

        parent = self.list.inner
        grupo_atual = object()
        for opt in options:
            grupo = opt.get("group")
            if grupo and grupo != grupo_atual:
                tk.Label(parent, text=str(grupo).upper(), bg=T.BG, fg=T.DIM,
                         font=T.font(7.4, "bold"), anchor="w").pack(
                             fill="x", padx=6, pady=(10, 3))
                grupo_atual = grupo
            row = self._row(parent, opt)
            row.pack(fill="x", pady=1)
            self._rows.append({"frame": row, "opt": opt})

        if not options:
            self._empty_row = tk.Label(parent, text=self.empty_text, bg=T.BG, fg=T.DIM,
                                       font=T.font(9.5))
            self._empty_row.pack(pady=26)

        if self.multi:
            self.count.configure(text="%d de %d selecionadas" % (len(self.selected), len(self.options)))
        else:
            self.count.configure(text="%d de %d opções" % (len(options), len(self.options)))
        self.total.configure(text="%d" % len(self.options))
        self._update_foot()
        if self._rows:
            alvo = 0
            if not self.multi and self.current is not None:
                for i, r in enumerate(self._rows):
                    if r["opt"].get("key") == self.current:
                        alvo = i
                        break
            self._highlight(alvo, scroll=True)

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
        meta = tk.Label(topo, text=opt.get("meta", ""), bg=base, fg=T.AMBER2,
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
            self._pintar(r["frame"], cor)
        if scroll:
            self._scroll_to(self._rows[i]["frame"])

    def _scroll_to(self, row):
        try:
            self.update_idletasks()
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
