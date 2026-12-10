"""Mapa vetorial do tracado, desenhado a mao com animacao leve."""
from __future__ import annotations

import math
import tkinter as tk

from . import theme as T

GRID_STEPS = (0.25, 0.5, 1, 2.5, 5, 10, 20)


class MapView(tk.Canvas):
    def __init__(self, master, bg=None, height=300, width=120):
        bg = bg or T.PANEL
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, height=height, width=width)
        self._bg = bg
        self._route = None
        self._cities = []
        self._progress = 0.0
        self._xy = []
        self._pts = []
        self._size = (0, 0)
        self._pending = None
        self._dash_item = None
        self._marker_items = []
        self._marker_pos = None
        self._dash = 0
        self._pulse = 0.0
        self._anim = None
        self.bind("<Configure>", self._on_configure)
        self.bind("<Destroy>", self._on_destroy)

    # ------------------------------------------------------------------
    def set_route(self, route, cities):
        self._route = route
        self._cities = cities or []
        self._progress = 0.0
        self._marker_pos = None
        self._draw()
        self._start_anim()

    def set_hover(self, _event=None):
        """O condition de hover do BaseMap: aqui o desenho basta ser preciso."""
        return

    def set_progress(self, p):
        p = max(0.0, min(1.0, float(p or 0)))
        if abs(p - self._progress) < 0.0008:
            return
        self._progress = p
        self._draw_marker()

    def clear(self):
        self._route = None
        self.delete("all")

    # ------------------------------------------------------------- ciclo
    def _on_configure(self, event):
        size = (event.width, event.height)
        if size == self._size:
            return
        self._size = size
        if self._pending:
            self.after_cancel(self._pending)
        self._pending = self.after(45, self._after_resize)

    def _after_resize(self):
        self._pending = None
        try:
            if self.winfo_exists():
                self._draw()
        except tk.TclError:
            pass

    def _on_destroy(self, event):
        if event.widget is not self:
            return
        self._stop_anim()
        if self._pending is not None:
            try:
                self.after_cancel(self._pending)
            except tk.TclError:
                pass
            self._pending = None

    def _on_hover(self, event=None):
        """Desenho barato enquanto o rato passa: reagir rapido sem refazer o mapa."""
        self.event_generate("<Motion>")

    def _start_anim(self):
        if self._anim is None:
            self._anim = self.after(120, self._tick_anim)

    def _stop_anim(self):
        if self._anim is not None:
            try:
                self.after_cancel(self._anim)
            except Exception:
                pass
            self._anim = None
        if self._pending is not None:
            try:
                self.after_cancel(self._pending)
            except Exception:
                pass
            self._pending = None

    def _tick_anim(self):
        self._anim = None
        try:
            if not self.winfo_exists():
                return
            if self.winfo_ismapped() and self._route:
                self._dash = (self._dash - 2) % 26
                if self._dash_item:
                    self.itemconfigure(self._dash_item, dashoffset=self._dash)
                self._pulse = (self._pulse + 0.055) % 1.0
                self._draw_pulse()
                self._anim = self.after(100, self._tick_anim)
                return
            self._anim = self.after(500, self._tick_anim)
        except tk.TclError:
            self._anim = None

    # ------------------------------------------------------------ desenho
    def _draw(self):
        self.delete("all")
        self._dash_item = None
        self._marker_items = []
        w = self.winfo_width() or 1
        h = self.winfo_height() or 1
        if w < 40 or h < 40:
            return
        T.round_rect(self, 0, 0, w, h, 12, fill=T.mix(self._bg, "#ffffff", 0.012), outline="")
        if not self._route:
            self.create_text(w / 2, h / 2 - 10, text="Mapa do tracado", fill=T.DIM, font=T.font(12, "bold"))
            self.create_text(w / 2, h / 2 + 14, text="Gere uma rota para ver o percurso",
                             fill=T.DIM, font=T.font(9))
            return

        pad_l, pad_r, pad_t, pad_b = 20, 20, 44, 54
        minx, maxx, miny, maxy = self._bounds()
        mid = (miny + maxy) / 2
        kx = math.cos(math.radians(mid)) or 1.0
        span_x = max(0.30, (maxx - minx) * kx)
        span_y = max(0.30, (maxy - miny))
        cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
        usable_w = w - pad_l - pad_r
        usable_h = h - pad_t - pad_b
        sx = usable_w / (span_x * 1.12)
        sy = usable_h / (span_y * 1.12)
        base = min(sx, sy)
        sx = max(base / 1.5, min(base * 1.5, sx))
        sy = max(base / 1.5, min(base * 1.5, sy))
        ox = pad_l + usable_w / 2
        oy = pad_t + usable_h / 2
        self._sc = (span_y, sy)

        def X(lon):
            return ox + (lon - cx) * kx * sx

        def Y(lat):
            return oy - (lat - cy) * sy

        def XL(x):
            return cx + (x - ox) / (kx * sx)

        def YL(y):
            return cy - (y - oy) / sy

        self._draw_grid(w, h, X, Y, XL, YL, min(sx, sy))

        for c in self._cities:
            x, y = X(c["lon"]), Y(c["lat"])
            if not (pad_l - 20 <= x <= w - pad_r + 20 and pad_t - 20 <= y <= h - pad_b + 20):
                continue
            r = 1.8 if c["tier"] == 3 else 1.3 if c["tier"] == 2 else 1.0
            self.create_oval(x - r, y - r, x + r, y + r, fill=T.mix(self._bg, T.MUTED, 0.28), outline="")

        pts = self._route["points"]
        xy = [(X(p["lon"]), Y(p["lat"])) for p in pts]
        self._xy = xy
        self._pts = pts
        flat = [c for pt in xy for c in pt]

        if len(flat) >= 4:
            n = len(xy) - 1
            for i in range(n):
                t = (i + 0.5) / max(1, n)
                color = (T.mix(T.GREEN, T.AMBER, t * 2.2) if t < 0.45
                         else T.mix(T.AMBER, T.ORANGE, (t - 0.45) * 1.9))
                self.create_line(*xy[i], *xy[i + 1], fill=T.mix(self._bg, color, 0.30), width=9,
                                 capstyle="round", joinstyle="round")
            for i in range(n):
                t = (i + 0.5) / max(1, n)
                color = (T.mix(T.GREEN, T.AMBER, t * 2.2) if t < 0.45
                         else T.mix(T.AMBER, T.ORANGE, (t - 0.45) * 1.9))
                self.create_line(*xy[i], *xy[i + 1], fill=color, width=3, capstyle="round",
                                 joinstyle="round")
            # a linha tracejada e smooth (curvas calculadas pelo Tk a cada pintura)
            self._dash_item = self.create_line(*flat, fill=T.mix(self._bg, "#ffffff", 0.55),
                                               dash=(2, 24), width=1.3, capstyle="round")
            self.itemconfigure(self._dash_item, dashoffset=self._dash)
            self._draw_chevrons(xy)

        self._draw_points(pts, xy, w)
        self._draw_labels(pts, xy, w, h)
        self._draw_chrome(w, h)
        self._draw_marker()

    def _bounds(self):
        pts = self._route["points"]
        lons = [p["lon"] for p in pts]
        lats = [p["lat"] for p in pts]
        return min(lons), max(lons), min(lats), max(lats)

    def _draw_grid(self, w, h, X, Y, XL, YL, px_per_deg):
        step = GRID_STEPS[-1]
        for cand in GRID_STEPS:
            if cand * px_per_deg >= 62:
                step = cand
                break
        lon0, lon1 = sorted((XL(24), XL(w - 24)))
        lat0, lat1 = sorted((YL(h - 40), YL(40)))
        lon = math.floor(lon0 / step) * step
        while lon <= lon1:
            x = X(lon)
            if 24 <= x <= w - 24:
                self.create_line(x, 46, x, h - 48, fill=T.mix(self._bg, "#ffffff", 0.026))
                self.create_text(x, 34, text=f"{abs(lon):.0f}°{'E' if lon >= 0 else 'W'}",
                                 fill=T.mix(self._bg, T.DIM, 0.75), font=T.font(7))
            lon += step
        lat = math.floor(lat0 / step) * step
        while lat <= lat1:
            y = Y(lat)
            if 46 <= y <= h - 48:
                self.create_line(16, y, w - 16, y, fill=T.mix(self._bg, "#ffffff", 0.026))
                self.create_text(18, y - 7, text=f"{abs(lat):.0f}°{'N' if lat >= 0 else 'S'}", anchor="w",
                                 fill=T.mix(self._bg, T.DIM, 0.75), font=T.font(7))
            lat += step

    def _draw_chevrons(self, xy):
        total = len(xy) - 1
        if total < 2:
            return
        for k in (1, 2, 3):
            i = int(total * k / 4)
            x1, y1 = xy[i]
            x2, y2 = xy[min(i + 1, total)]
            if math.hypot(x2 - x1, y2 - y1) < 10:
                continue
            ang = math.atan2(y2 - y1, x2 - x1)
            for s in (-0.5, 0.5):
                self.create_line(x1, y1, x1 + 6.5 * math.cos(ang + s), y1 + 6.5 * math.sin(ang + s),
                                 fill=T.mix(self._bg, "#ffffff", 0.8), width=1.5, capstyle="round")

    def _draw_points(self, pts, xy, w):
        forced_i = 0
        for i, (p, (x, y)) in enumerate(zip(pts, xy)):
            kind = p["kind"]
            if kind == "origin":
                self.create_oval(x - 10, y - 10, x + 10, y + 10, outline=T.mix(self._bg, T.GREEN, 0.4), width=1.4)
                self.create_oval(x - 5.5, y - 5.5, x + 5.5, y + 5.5, fill=T.GREEN, outline=self._bg, width=2)
            elif kind == "dest":
                self.create_oval(x - 10, y - 10, x + 10, y + 10, outline=T.mix(self._bg, T.ORANGE, 0.5), width=1.4)
                self.create_oval(x - 5.5, y - 5.5, x + 5.5, y + 5.5, fill=T.ORANGE, outline=self._bg, width=2)
            elif p.get("forced"):
                forced_i += 1
                d = 7.2
                self.create_polygon(x, y - d, x + d, y, x, y + d, x - d, y,
                                    fill=T.AMBER, outline=self._bg, width=1.6)
                self.create_text(x, y + 0.5, text=str(forced_i), fill=T.ON_ACCENT, font=T.font(7, "bold"))
            elif p["stop"]:
                self.create_oval(x - 4.4, y - 4.4, x + 4.4, y + 4.4, fill=T.AMBER, outline=self._bg, width=1.8)
            else:
                self.create_oval(x - 2.2, y - 2.2, x + 2.2, y + 2.2, fill=T.mix(self._bg, T.MUTED, 0.85), outline="")

    def _draw_labels(self, pts, xy, w, h):
        placed = []
        for i, (p, (x, y)) in enumerate(zip(pts, xy)):
            if p["kind"] == "via" and not (p["stop"] or p.get("forced")):
                continue
            name = p["name"]
            sub = p["arrive"]
            f_name = T.font(9, "bold")
            f_sub = T.mono_font(8)
            tw = max(T.measure(f_name, name), T.measure(f_sub, sub))
            bw, bh = tw + 14, 32
            side = 1 if x < w * 0.55 else -1
            bx = x + 13 if side > 0 else x - 13 - bw
            by = y - bh / 2
            bx = max(10, min(w - bw - 10, bx))
            by = max(34, min(h - bh - 12, by))
            box = (bx, by, bx + bw, by + bh)
            clash = any(not (box[2] < o[0] or box[0] > o[2] or box[3] < o[1] or box[1] > o[3]) for o in placed)
            if clash:
                by = y + bh / 2 + 6 if by + bh / 2 < y else y - bh / 2 - 6
                by = max(34, min(h - bh - 12, by - bh / 2))
                box = (bx, by, bx + bw, by + bh)
                if any(not (box[2] < o[0] or box[0] > o[2] or box[3] < o[1] or box[1] > o[3]) for o in placed):
                    continue
            placed.append(box)
            T.round_rect(self, bx, by, bx + bw, by + bh, 7,
                         fill=T.mix(self._bg, T.PANEL2, 0.9), outline=T.mix(self._bg, "#ffffff", 0.06))
            color = T.ORANGE if p["kind"] == "dest" else T.GREEN if p["kind"] == "origin" else T.TXT
            self.create_text(bx + 7, by + 10, text=name, anchor="w", fill=color, font=f_name)
            self.create_text(bx + 7, by + 23, text=sub, anchor="w", fill=T.MUTED, font=f_sub)

    def _draw_chrome(self, w, h):
        r = self._route
        style = {"rapida": "RÁPIDA", "cenica": "CÉNICA", "economica": "ECONÓMICA"}.get(
            r.get("style", ""), "")
        self.create_text(16, 22, anchor="w", fill=T.mix(self._bg, T.MUTED, 0.9),
                         text=f'{style} · {r["total_km"]:.0f} km', font=T.font(7.5, "bold"))
        # bussola
        cx, cy = w - 26, 26
        self.create_oval(cx - 11, cy - 11, cx + 11, cy + 11, outline=T.mix(self._bg, "#ffffff", 0.07))
        self.create_polygon(cx, cy - 8, cx + 3.2, cy + 1, cx, cy - 1.5, cx - 3.2, cy + 1,
                            fill=T.mix(self._bg, T.AMBER, 0.6), outline="")
        self.create_polygon(cx, cy + 8, cx + 3.2, cy + 1, cx, cy + 3, cx - 3.2, cy + 1,
                            fill=T.mix(self._bg, T.MUTED, 0.7), outline="")
        # legenda
        x = 18
        for label, color in (("origem", T.GREEN), ("paragem", T.AMBER), ("destino", T.ORANGE)):
            self.create_oval(x, h - 22, x + 7, h - 15, fill=color, outline="")
            self.create_text(x + 12, h - 18.5, text=label, anchor="w", fill=T.DIM, font=T.font(7.5))
            x += T.measure(T.font(7.5), label) + 26
        # escala
        km_per_px = 111.0 / max(0.001, (self._sc[1] if self._sc else 1))
        bar_km = 100
        for target in (25, 50, 100, 200, 300, 500, 1000, 2000):
            if target / km_per_px <= w * 0.22:
                bar_km = target
        bar = bar_km / km_per_px
        bx = w - 18 - bar
        self.create_line(bx, h - 18, bx + bar, h - 18, fill=T.mix(self._bg, T.MUTED, 0.9), width=1.2)
        for sx in (bx, bx + bar):
            self.create_line(sx, h - 22, sx, h - 14, fill=T.mix(self._bg, T.MUTED, 0.9), width=1.2)
        self.create_text(bx + bar / 2, h - 26, text=f"{bar_km} km", anchor="s", fill=T.DIM, font=T.font(7.5))

    # ------------------------------------------------------------ marcador
    def _draw_marker(self):
        for item in self._marker_items:
            try:
                self.delete(item)
            except Exception:
                pass
        self._marker_items = []
        self._marker_pos = None
        if not self._route or len(self._xy) < 2:
            return
        pts = self._pts
        total = sum(pts[i + 1]["km_from_start"] - pts[i]["km_from_start"] for i in range(len(pts) - 1)) or 1
        target = self._progress * total
        for i in range(len(pts) - 1):
            d0 = pts[i]["km_from_start"]
            d1 = pts[i + 1]["km_from_start"]
            if d0 <= target <= d1:
                t = (target - d0) / max(1e-6, (d1 - d0))
                x = self._xy[i][0] + (self._xy[i + 1][0] - self._xy[i][0]) * t
                y = self._xy[i][1] + (self._xy[i + 1][1] - self._xy[i][1]) * t
                self._marker_pos = (x, y)
                ring = self.create_oval(x - 8, y - 8, x + 8, y + 8, fill="",
                                        outline=T.mix(self._bg, T.CYAN, 0.55), tags="mk")
                dot = self.create_oval(x - 4.2, y - 4.2, x + 4.2, y + 4.2, fill=T.CYAN,
                                       outline=self._bg, width=1.4, tags="mk")
                self._marker_items = [ring, dot]
                break

    def _draw_pulse(self):
        if not self._marker_pos or not self._marker_items:
            return
        x, y = self._marker_pos
        if len(self._marker_items) > 2:
            self.delete(self._marker_items[2])
            self._marker_items = self._marker_items[:2]
        p = self._pulse
        rr = 8 + 9 * p
        color = T.mix(T.CYAN, self._bg, min(0.92, 0.3 + p * 0.62))
        item = self.create_oval(x - rr, y - rr, x + rr, y + rr, outline=color, tags="mk")
        self.tag_lower(item, self._marker_items[0])
        self._marker_items.append(item)