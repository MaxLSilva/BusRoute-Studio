"""HUD flutuante, sempre por cima do jogo."""
from __future__ import annotations

import tkinter as tk

from . import theme as T
from . import winutil

TRANSPARENT = "#010203"


class HudWindow(tk.Toplevel):
    def __init__(self, master, on_close=None, width=468, height=176):
        super().__init__(master)
        self.on_close = on_close
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        try:
            self.attributes("-alpha", 0.95)
            self.attributes("-transparentcolor", TRANSPARENT)
        except Exception:
            pass
        self.configure(bg=TRANSPARENT)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{width}x{height}+{sw - width - 42}+{sh - height - 96}")
        self.canvas = tk.Canvas(self, bg=TRANSPARENT, highlightthickness=0, bd=0,
                                width=width, height=height)
        self.canvas.pack(fill="both", expand=True)
        self._cw, self._ch = width, height
        self._click_through = False
        self._live = None
        self._route = None
        self._drag = (0, 0)
        self.canvas.bind("<Button-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._move)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self._drag_moved = False
        self.render()

    # ------------------------------------------------------------------
    def _press(self, e):
        self._drag = (e.x_root - self.winfo_x(), e.y_root - self.winfo_y())
        self._drag_moved = False

    def _move(self, e):
        dx, dy = self._drag
        self.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")
        self._drag_moved = True

    def _release(self, e):
        if not self._drag_moved and e.x > self._cw - 40 and e.y < 40:
            self.close()

    def close(self):
        try:
            self.destroy()
        except Exception:
            pass
        if self.on_close:
            self.on_close()

    # ------------------------------------------------------------------
    def set_click_through(self, enabled):
        self._click_through = enabled
        winutil.set_click_through(self, enabled)

    def update_live(self, live, route):
        self._live = live
        self._route = route
        self.render()

    # ------------------------------------------------------------------
    def render(self):
        c = self.canvas
        c.delete("all")
        w, h = self._cw, self._ch
        T.round_rect(c, 1, 1, w - 1, h - 1, 16, fill=T.mix(T.PANEL, "#000000", 0.25), outline=T.LINE2)

        live = self._live or {}
        route = self._route
        mode = live.get("mode")
        connected = mode in ("game", "demo")
        accent = T.GREEN if mode == "game" else T.AMBER if mode == "demo" else T.DIM

        # cabecalho
        c.create_oval(18, 17, 24, 23, fill=T.AMBER, outline="")
        c.create_text(32, 20, text="BUSBROUTE STUDIO", anchor="w", fill=T.TXT, font=T.font(7.5, "bold"))
        label = (live.get("mode_label") or "a espera do jogo").upper()
        f = T.font(7, "bold")
        pw = T.measure(f, label) + 26
        px = w - 44 - pw
        T.round_rect(c, px, 9, px + pw, 30, 10, fill=T.mix(T.PANEL, accent, 0.14), outline="")
        c.create_oval(px + 9, 17, px + 15, 23, fill=accent, outline="")
        c.create_text(px + 21, 19.5, text=label, anchor="w", fill=accent, font=f)
        T.round_rect(c, w - 37, 7, w - 9, 35, 8, fill=T.mix(T.PANEL, "#ffffff", 0.06), outline="")
        c.create_text(w - 23, 20.5, text="×", anchor="center", fill=T.MUTED, font=T.font(12, "bold"))

        if not route:
            c.create_text(w / 2, h / 2 + 6, text="Gere uma rota no BusRoute Studio", fill=T.DIM, font=T.font(10))
            return

        nxt = live.get("next")
        c.create_text(18, 46, text="PRÓXIMA PARADA", anchor="w", fill=T.DIM, font=T.font(7.5, "bold"))
        c.create_oval(18, 65, 26, 73, fill=T.AMBER, outline="")
        c.create_text(34, 70, text=(nxt["name"] if nxt else route["destination"]["name"]), anchor="w",
                      fill=T.TXT, font=T.font(16, "bold"))
        km = live.get("next_in_km")
        c.create_text(w - 20, 66, text=(f"{km:.1f} km" if km is not None else "--"),
                      anchor="e", fill=T.AMBER, font=T.mono_font(14, "bold"))
        c.create_text(w - 20, 86, text="ETA " + (live.get("eta") or route["arrive"]), anchor="e",
                      fill=T.MUTED, font=T.mono_font(9, "bold"))

        # barra de progresso
        x1, x2, y = 18, w - 20, 108
        prog = live.get("progress", 0) or 0
        T.round_rect(c, x1, y, x2, y + 7, 3.5, fill=T.PANEL2, outline="")
        if prog > 0.003:
            T.round_rect(c, x1, y, max(x1 + 8, x1 + (x2 - x1) * prog), y + 7, 3.5, fill=T.AMBER, outline="")
            cx = x1 + (x2 - x1) * prog
            c.create_oval(cx - 5, y - 1.5, cx + 5, y + 8.5, fill=T.ON_ACCENT, outline="")
        c.create_text(18, y + 22, text=f"{prog * 100:.0f}% concluído", anchor="w", fill=T.DIM, font=T.font(8))
        c.create_text(w - 20, y + 22, text=f'faltam {live.get("remaining_km", 0):.0f} km', anchor="e",
                      fill=T.DIM, font=T.font(8))

        # rodape
        c.create_line(18, h - 34, w - 18, h - 34, fill=T.LINE)
        speed = live.get("speed_kmh", 0) or 0
        c.create_text(18, h - 17, text=f"{speed:.0f} km/h", anchor="w", fill=T.TXT, font=T.mono_font(10, "bold"))
        c.create_text(96, h - 17, text="·  " + route["id"], anchor="w", fill=T.DIM, font=T.font(8))
        c.create_text(w - 20, h - 17, text=route["title"], anchor="e", fill=T.MUTED, font=T.font(8))