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
                 fill=T.AMBER, hover=None, fg="#10151c", font=None, border=None,
                 bg=None, padx=18, anchor_icon=None):
        bg = bg or master.cget("bg")
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, height=height, width=width or 10)
        self._text = text
        self._cmd = command
        self._radius = radius
        self._fill = fill
        self._hover = hover or T.lighten(fill, 0.12)
        self._fg = fg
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
def card(master, bg=T.PANEL, line=T.LINE, pad=0):
    """Frame com aparencia de cartao (borda de 1px)."""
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
    def __init__(self, master, height=6, color=T.AMBER, bg=None):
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
            try:
                prev.destroy()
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
class ChoiceDialog(tk.Toplevel):
    """Lista de opcoes com procura, no estilo do resto da app.

    Cada opcao e um dicionario com key/name e, opcionalmente, sub e meta
    (texto a direita, por exemplo o preco ou a potencia).
    """

    def __init__(self, master, title, options, subtitle=None, current=None, on_pick=None,
                 width=560, height=520, multi=False, on_apply=None):
        super().__init__(master)
        self.configure(bg=T.BG)
        self.transient(master)
        self.title(title)
        self.on_pick = on_pick
        self.on_apply = on_apply
        self.options = list(options)
        self.current = current
        self.multi = multi
        if multi:
            if isinstance(current, (list, tuple, set)):
                self.selected = [k for k in current]
            elif current is None:
                self.selected = []
            else:
                self.selected = [current]
        else:
            self.selected = []
        self._rows = []
        self._visible = list(self.options)
        mw, mh = master.winfo_width(), master.winfo_height()
        x = master.winfo_rootx() + max(10, (mw - width) // 2)
        y = master.winfo_rooty() + max(10, (mh - height) // 2)
        self.geometry("%dx%d+%d+%d" % (width, height, max(4, x), max(4, y)))
        self.minsize(420, 340)

        head = tk.Frame(self, bg=T.BG)
        head.pack(fill="x", padx=18, pady=(16, 2))
        tk.Label(head, text=title, bg=T.BG, fg=T.TXT, font=T.font(14, "bold")).pack(anchor="w")
        tk.Label(head, text=subtitle or "Escolhe uma opção da lista",
                 bg=T.BG, fg=T.MUTED, font=T.font(8.5)).pack(anchor="w", pady=(2, 0))

        search = tk.Frame(self, bg=T.PANEL2, highlightthickness=1, highlightbackground=T.LINE)
        search.pack(fill="x", padx=18, pady=(10, 8))
        self.entry = tk.Entry(search, bg=T.PANEL2, fg=T.TXT, insertbackground=T.TXT,
                              relief="flat", font=T.font(10), highlightthickness=0)
        self.entry.pack(fill="x", ipady=6, padx=10)
        self.entry.bind("<KeyRelease>", lambda e: self._filter(self.entry.get()))

        self.list = ScrollFrame(self, bg=T.BG)
        self.list.pack(fill="both", expand=True, padx=16)

        foot = tk.Frame(self, bg=T.BG)
        foot.pack(fill="x", padx=18, pady=(8, 14))
        self.count = tk.Label(foot, text="", bg=T.BG, fg=T.DIM, font=T.font(8))
        self.count.pack(side="left")
        RBtn(foot, text="Fechar", command=self.destroy, height=30, radius=9,
             fill=T.mix(T.BG, "#ffffff", 0.05), hover=T.RAISE, fg=T.MUTED,
             font=T.font(8.5, "bold"), padx=14, bg=T.BG).pack(side="right")
        if multi:
            RBtn(foot, text="Aplicar", command=self._apply, height=30, radius=9,
                 fill=T.AMBER, hover=T.AMBER2, fg="#12151b",
                 font=T.font(8.5, "bold"), padx=14, bg=T.BG).pack(side="right", padx=(0, 8))
            RBtn(foot, text="Limpar", command=self._limpar, height=30, radius=9,
                 fill=T.mix(T.BG, "#ffffff", 0.05), hover=T.RAISE, fg=T.MUTED,
                 font=T.font(8.5, "bold"), padx=12, bg=T.BG).pack(side="left", padx=(8, 0))

        self._render(self.options)
        self.bind("<Escape>", lambda e: self.destroy())
        self.entry.focus_set()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    @staticmethod
    def _norm(text):
        import unicodedata
        text = unicodedata.normalize("NFKD", str(text))
        return "".join(c for c in text if not unicodedata.combining(c)).casefold()

    def _filter(self, text):
        needle = self._norm(text).strip()
        if not needle:
            self._visible = list(self.options)
            self._render(self._visible)
            return
        keep = [o for o in self.options
                if needle in self._norm(o.get("name", "")) or needle in self._norm(o.get("sub", ""))]
        self._visible = keep
        self._render(keep)

    def _render(self, options):
        self._visible = list(options)
        for row in self._rows:
            row.destroy()
        self._rows = []
        for opt in options:
            row = self._row(self.list.inner, opt)
            row.pack(fill="x", pady=2)
            self._rows.append(row)
        if self.multi:
            self.count.configure(text="%d de %d selecionadas · %d opções" %
                                      (len(self.selected), len(self.options), len(options)))
        else:
            self.count.configure(text="%d de %d opções" % (len(options), len(self.options)))

    def _row(self, parent, opt):
        chosen = opt.get("key") in self.selected if self.multi else opt.get("key") == self.current
        base = T.mix(T.PANEL2, T.AMBER, 0.10) if chosen else T.PANEL2
        row = tk.Frame(parent, bg=base, highlightthickness=1,
                       highlightbackground=T.mix(T.PANEL2, T.AMBER, 0.45) if chosen else T.LINE,
                       cursor="hand2")
        inner = tk.Frame(row, bg=base)
        inner.pack(fill="x", padx=12, pady=8)
        label = opt.get("name", "")
        if self.multi and chosen:
            label = "%d.  %s" % (self.selected.index(opt.get("key")) + 1, label)
        name = tk.Label(inner, text=label, bg=base, fg=T.TXT,
                        font=T.font(10, "bold"), anchor="w")
        name.pack(side="left")
        meta = tk.Label(inner, text=opt.get("meta", ""), bg=base, fg=T.AMBER2,
                        font=T.mono_font(9, "bold"), anchor="e")
        meta.pack(side="right")
        sub = tk.Label(row, text=opt.get("sub", ""), bg=base, fg=T.MUTED,
                       font=T.font(8), anchor="w", justify="left")
        sub.pack(fill="x", padx=12, pady=(0, 8))
        widgets = (row, inner, name, meta, sub)

        def hover(on):
            color = T.mix(base, "#ffffff", 0.05) if on else base
            for w in widgets:
                try:
                    w.configure(bg=color)
                except tk.TclError:
                    pass

        for w in widgets:
            w.bind("<Enter>", lambda e: hover(True))
            w.bind("<Leave>", lambda e: hover(False))
            w.bind("<Button-1>", lambda e, k=opt.get("key"): self._pick(k))
        return row

    def _pick(self, key):
        if self.multi:
            if key in self.selected:
                self.selected.remove(key)
            else:
                self.selected.append(key)
            self._render(self._visible)
            return
        cb = self.on_pick
        self.destroy()
        if cb:
            cb(key)

    def _limpar(self):
        """Desmarca tudo de uma vez (a lista fica pronta a receber a nova rota)."""
        self.selected = []
        self._render(self._visible)

    def _apply(self):
        cb = self.on_apply
        known = {opt.get("key") for opt in self.options}
        chosen = [k for k in self.selected if k in known]
        self.destroy()
        if cb:
            cb(chosen)
