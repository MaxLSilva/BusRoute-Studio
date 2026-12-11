"""Mapa vetorial do tracado, desenhado a mao com animacao leve."""
from __future__ import annotations

import math
import queue
import threading
import time
import tkinter as tk

from busroute import gamemap, roadnet

from . import gfx
from . import theme as T

GRID_STEPS = (0.25, 0.5, 1, 2.5, 5, 10, 20)

# estilo das estradas reais por baixo da rota (sutil: a rota manda no ecra)
ESTILO_ESTRADAS = {
    "freeway": (0.30, 1.7),
    "divided": (0.18, 1.3),
    "local": (0.09, 1.0),
}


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
        self._poll_id = None
        self._pulse = 0.0
        self._anim = None
        self._estradas = None          # TileCache do HaulMP (estradas reais)
        self._xy_estrada = None        # polilinha da rota sobre as vias reais
        self._comp_estrada = []        # km cumulativos da polilinha na estrada
        self._traco_gen = 0
        self._estrada_gen = 0
        self._estrada_worker = None
        self._estrada_q = queue.Queue()
        self._estrada_pump = None
        self._zoom = 1.0               # multiplicador sobre o enquadramento
        self._pan = [0.0, 0.0]         # deslocamento em px (arrasto do rato)
        self._tres_d = False           # modo 3D (perspetiva de GPS)
        self._ctl_boxes = []           # retangulos dos botoes (para nao arrastar)
        self._ctl_hover = None         # botao sob o rato (brilho extra)
        self._arrasto_ref = None
        self._arrasto_moveu = False
        # O mapa e um objeto interativo: arrastar move, a roda amplia e os
        # botoes do canto fazem zoom/3D/recentrar. Os botoes sao tratados no
        # proprio canvas (e nao com tag_bind dos itens) para que o clique
        # continue a funcionar mesmo quando o desenho e refeito por baixo.
        self.configure(takefocus=1, cursor="fleur")
        self._ctl_press = None          # botao onde o rato desceu
        self.bind("<Configure>", self._on_configure)
        self.bind("<Destroy>", self._on_destroy)
        self.bind("<MouseWheel>", self._zoom_roda)
        self.bind("<Button-4>", lambda e: self._zoom_roda(e, +1))
        self.bind("<Button-5>", lambda e: self._zoom_roda(e, -1))
        self.bind("<ButtonPress-1>", self._pega_arrasto)
        self.bind("<B1-Motion>", self._no_arrasto)
        self.bind("<ButtonRelease-1>", self._solta_arrasto)
        self.bind("<Double-Button-1>", self._duplo_clique)
        self.bind("<Motion>", self._passa_rato)
        self.bind("<Leave>", self._sai_rato)
        self.bind("<KeyPress-plus>", lambda e: self._zoom_tecla(1.45))
        self.bind("<KeyPress-equal>", lambda e: self._zoom_tecla(1.45))
        self.bind("<KeyPress-KP_Add>", lambda e: self._zoom_tecla(1.45))
        self.bind("<KeyPress-minus>", lambda e: self._zoom_tecla(1 / 1.45))
        self.bind("<KeyPress-KP_Subtract>", lambda e: self._zoom_tecla(1 / 1.45))
        self.bind("<KeyPress-0>", lambda e: self._recentrar())
        self.bind("<KeyPress-Left>", lambda e: self._mover(-40, 0))
        self.bind("<KeyPress-Right>", lambda e: self._mover(40, 0))
        self.bind("<KeyPress-Up>", lambda e: self._mover(0, -40))
        self.bind("<KeyPress-Down>", lambda e: self._mover(0, 40))

    # --------------------------------------------------------- interacao
    def _zoom_roda(self, event, sentido=None):
        """Zoom centrado no cursor: o ponto geografico sob o rato fica posto."""
        if not self._route:
            return "break"
        if sentido is None:
            fator = 1.25 ** ((event.delta or 0) / 120.0)
        else:
            fator = 1.25 ** sentido
        self._aplicar_zoom(fator, event.x, event.y)
        return "break"

    def _zoom_tecla(self, fator):
        if not self._route:
            return "break"
        try:
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return "break"
        self._aplicar_zoom(fator, w * 0.5, h * 0.5)
        return "break"

    def _mover(self, dx, dy):
        if not self._route:
            return "break"
        self._pan[0] += dx
        self._pan[1] += dy
        try:
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return "break"
        self._limitar_pan(w, h)
        self._draw()
        return "break"

    def _recentrar(self):
        self._zoom = 1.0
        self._pan = [0.0, 0.0]
        self._ctl_hover = None
        self._draw()
        return "break"

    def _duplo_clique(self, event):
        if not self._route:
            return "break"
        qual = self._ctl_no_ponto(event.x, event.y)
        if qual:
            # dois cliques rapidos num botao sao dois cliques, nao um zoom:
            # o Tk entrega o segundo press so ao <Double-Button-1>.
            self._ctl_clicou(qual)
            return "break"
        self.focus_set()
        self._aplicar_zoom(1.6, event.x, event.y)
        return "break"

    def _passa_rato(self, event):
        qual = self._ctl_no_ponto(event.x, event.y)
        if qual != self._ctl_hover:
            self._ctl_hover = qual
            try:
                self.delete("ctl")
                w, h = self.winfo_width(), self.winfo_height()
                self._draw_controles(w, h)
            except tk.TclError:
                return
        try:
            self.configure(cursor="hand2" if qual else "fleur")
        except tk.TclError:
            pass

    def _sai_rato(self, _event=None):
        if self._ctl_hover is None:
            return
        self._ctl_hover = None
        try:
            self.delete("ctl")
            w, h = self.winfo_width(), self.winfo_height()
            self._draw_controles(w, h)
            self.configure(cursor="fleur")
        except tk.TclError:
            pass

    def _ctl_no_ponto(self, x, y):
        boxes = getattr(self, "_ctl_zones", None) or []
        for x0, y0, x1, y1, qual in boxes:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return qual
        return None

    def _aplicar_zoom(self, fator, mx, my):
        try:
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if w < 40 or h < 40:
            return
        novo = max(1.0, min(48.0, self._zoom * fator))
        if novo == self._zoom:
            return
        f = novo / self._zoom
        cxs, cys = w * 0.5, h * 0.5
        # (fit - c)*z + c + p = constante no ponto do rato
        self._pan[0] += (mx - cxs - self._pan[0]) * (1.0 - f)
        self._pan[1] += (my - cys - self._pan[1]) * (1.0 - f)
        self._zoom = novo
        self._limitar_pan(w, h)
        self._draw()

    def _limitar_pan(self, w, h):
        margem = w * 1.5 + 40
        self._pan[0] = max(-margem, min(margem, self._pan[0]))
        margem_y = h * 1.5 + 40
        self._pan[1] = max(-margem_y, min(margem_y, self._pan[1]))

    def _pega_arrasto(self, event):
        try:
            self.focus_set()
        except tk.TclError:
            pass
        qual = self._ctl_no_ponto(event.x, event.y)
        if qual:
            self._ctl_press = qual
            self._arrasto_ref = None          # clique num botao: nao arrasta
            return
        self._ctl_press = None
        self._arrasto_moveu = False
        self._arrasto_ref = (event.x, event.y, self._pan[0], self._pan[1])

    def _no_arrasto(self, event):
        if not self._arrasto_ref:
            return
        rx, ry, px, py = self._arrasto_ref
        novo_x = px + (event.x - rx)
        novo_y = py + (event.y - ry)
        try:
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        antes_x, antes_y = self._pan
        self._pan[0], self._pan[1] = novo_x, novo_y
        self._limitar_pan(w, h)
        dx = self._pan[0] - antes_x
        dy = self._pan[1] - antes_y
        if not dx and not dy:
            return
        self._arrasto_moveu = True
        # Arrastar move o desenho ja feito. Refazer estradas, etiquetas e o
        # bitmap da rota a cada pixel do rato bloqueava 90-240 ms por evento.
        if self.find_withtag("mapa_pan"):
            self.move("mapa_pan", dx, dy)
        else:
            self._draw()

    def _solta_arrasto(self, event=None):
        qual = self._ctl_press
        moveu = self._arrasto_moveu
        self._ctl_press = None
        self._arrasto_moveu = False
        self._arrasto_ref = None
        if moveu:
            # Um unico desenho completo no fim acerta os limites e os rotulos
            # que passaram a estar dentro da janela.
            self._draw()
        if not qual or event is None:
            return
        # so conta como clique se o rato subir sobre o mesmo botao
        if self._ctl_no_ponto(event.x, event.y) == qual:
            self._ctl_clicou(qual)

    def _ctl_clicou(self, qual):
        try:
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if qual == "reset":
            self._zoom = 1.0
            self._pan = [0.0, 0.0]
            self._tres_d = False
        elif qual == "tresd":
            self._tres_d = not self._tres_d
            self._pan = [0.0, 0.0]
        else:
            self._aplicar_zoom(1.45 if qual == "mais" else 1.0 / 1.45, w * 0.5, h * 0.5)
            return
        self._draw()

    # ------------------------------------------------------------------
    def set_route(self, route, cities):
        self._route = route
        self._cities = cities or []
        self._progress = 0.0
        self._marker_pos = None
        self._zoom = 1.0
        self._pan = [0.0, 0.0]
        self._tres_d = False
        self._xy_estrada = None
        self._comp_estrada = []
        self._xy_traco_px = None
        self._traco_gen += 1
        self._draw()
        self._start_anim()
        self._lancar_tracado()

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
        self._xy_estrada = None
        self._comp_estrada = []
        self._xy_traco_px = None
        self._traco_gen += 1
        self.delete("all")

    def attach_basemap(self, provider):
        """Liga as estradas reais do HaulMP (busroute.gamemap.TileCache).

        O mapa passa a desenhar as vias do jogo por baixo da rota e o traco
        da rota assenta na malha real: quando os tiles chegam, o traco volta
        a desenhar-se sobre as estradas, sem reinicios nem piscadelas.
        """
        if provider is None or provider is getattr(self, "_estradas", None):
            return
        self._estradas = provider
        self._traco_gen += 1
        self._xy_estrada = None
        self._comp_estrada = []
        self._xy_traco_px = None
        if self._route:
            self._draw()
            self._lancar_tracado()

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
        self._estrada_gen += 1          # o fio do tracado sai sem tocar no Tk
        self._traco_gen += 1
        if self._estrada_pump is not None:
            try:
                self.after_cancel(self._estrada_pump)
            except Exception:
                pass
            self._estrada_pump = None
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
        # Canvas de 1 px (a janela a ser montada, testes, ecra minimo): sem
        # escala nao ha desenho possivel e a divisao por zero rebentava aqui.
        if not (usable_w > 0 and usable_h > 0):
            self._sc = (span_y, 0.0)
            return
        self._sc = (span_y, sy * self._zoom)

        # o enquadramento automatico e so o ponto de partida: o utilizador
        # amplia e arrasta por cima (o cursor fica posto no zoom)
        zoom = self._zoom
        panx, pany = self._pan
        cxs, cys = w * 0.5, h * 0.5

        def X(lon):
            return (ox + (lon - cx) * kx * sx - cxs) * zoom + cxs + panx

        def Y(lat):
            return (oy - (lat - cy) * sy - cys) * zoom + cys + pany

        def XL(x):
            fx = (x - cxs - panx) / zoom + cxs
            return cx + (fx - ox) / (kx * sx)

        def YL(y):
            fy = (y - cys - pany) / zoom + cys
            return cy - (fy - oy) / sy

        if self._tres_d:
            self._draw_3d(w, h, X, Y, XL, YL)
            self.addtag_all("mapa_pan")
            self._draw_controles(w, h)
            self._draw_marker()
            return

        self._draw_grid(w, h, X, Y, XL, YL, min(sx, sy) * zoom)
        self._draw_roads_reais(w, h, X, Y, XL, YL)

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
        # Com estradas reais ligadas, o traco da rota segue as vias do jogo
        # (polilinha lon/lat do grafo convertida pela MESMA projecao);
        # os pontos e as etiquetas continuam nos sitios exatos das cidades.
        if self._xy_estrada:
            xy_traco = [(X(lon), Y(lat)) for lon, lat in self._xy_estrada]
        else:
            xy_traco = xy
        self._xy_traco_px = xy_traco
        flat = [c for pt in xy_traco for c in pt]

        if len(flat) >= 4:
            foto = self._foto_rota(xy_traco, w, h)
            if foto is not None:
                self._rota_foto = foto
                # O bitmap e independente do arrasto; o deslocamento entra
                # na posicao da imagem. Assim arrastar nunca o regenera.
                self.create_image(panx, pany, image=foto, anchor="nw")
            else:
                # sem motor grafico: o Tk desenha como sempre fez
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
            self._draw_chevrons(xy_traco)

        self._draw_points(pts, xy, w)
        self._draw_labels(pts, xy, w, h)
        self.addtag_all("mapa_pan")
        self._draw_chrome(w, h)
        self._draw_controles(w, h)
        self._draw_marker()

    def _foto_rota(self, xy, w, h):
        """Tracado renderizado pelo motor GDI+ (antialiasing de verdade).

        Devolve um PhotoImage com o brilho e o traco do percurso, ou None se o
        motor não estiver pronto (nesse caso o Tk desenha como sempre fez).
        Fica em cache: só muda quando a rota ou o tamanho mudam, por isso a
        animacao do marcador continua a ser a unica coisa a repaint por frame.
        """
        if not gfx.pronto() or len(xy) < 2:
            return None
        r = self._route or {}
        panx, pany = self._pan
        # Com o enquadramento completo a rota cabe toda no bitmap: o
        # deslocamento fica de fora da chave e arrastar reaproveita a imagem.
        # Ampliado, a chave inclui o pan para o bitmap trazer a parte visivel.
        pan_chave = (int(panx), int(pany)) if self._zoom > 1.001 else None
        chave = (w, h, r.get("id"), r.get("total_km"), len(xy), self._traco_gen,
                 round(self._zoom, 3), self._tres_d, pan_chave)
        if getattr(self, "_foto_chave", None) == chave:
            return getattr(self, "_rota_foto", None)
        local = [(x - panx, y - pany) for x, y in xy]
        n = len(local) - 1
        # fatias de ~30 segmentos: gradiente suave com poucas idas ao motor
        por = max(1, (n + 29) // 30)
        passes = ((10.0, 0.20), (5.5, 0.50), (3.0, 1.0))
        lista = []
        for largura, mistura in passes:
            for i in range(0, n, por):
                fatia = local[i:i + por + 1]
                if len(fatia) < 2:
                    continue
                t = min(1.0, (i + (len(fatia) - 1) / 2.0) / max(1, n))
                cor = (T.mix(T.GREEN, T.AMBER, t * 2.2) if t < 0.45
                       else T.mix(T.AMBER, T.ORANGE, (t - 0.45) * 1.9))
                if mistura < 1.0:
                    cor = T.mix(self._bg, cor, mistura)
                d = "M %.1f %.1f" % fatia[0] + "".join(" L %.1f %.1f" % pt for pt in fatia[1:])
                lista.append(("forma", d, None, cor, largura))
        foto = gfx.gerar_quadro(lista, w, h)
        if foto is None:
            return None
        self._foto_chave = chave
        self._rota_foto = foto
        return foto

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
            # a faixa da legenda (h-26..h-12) fica livre: sem isto um cartao de
            # cidade no fundo do mapa aparecia cortado por "origem/paragem/destino"
            by = max(34, min(h - bh - 34, by))
            box = (bx, by, bx + bw, by + bh)
            clash = any(not (box[2] < o[0] or box[0] > o[2] or box[3] < o[1] or box[1] > o[3]) for o in placed)
            if clash:
                by = y + bh / 2 + 6 if by + bh / 2 < y else y - bh / 2 - 6
                by = max(34, min(h - bh - 34, by - bh / 2))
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

    # ------------------------------------------------------------- 3D / GPS
    def _draw_3d(self, w, h, X, Y, XL, YL):
        """Vista 3D de GPS: perspetiva inclinada sobre as estradas reais.

        A projecao embaixa e a mesma do modo plano (enquadramento + zoom +
        arrasto); a inclinacao aplica-se DEPOIS, ponto a ponto, por isso o
        assente nas vias continua milimetrico. Os tracos (estradas e rota)
        vão ao motor grafico como caminhos projectados; os chips das cidades
        ficam no Tk, nas posicoes projectadas.
        """
        foco = h * 1.45
        cos_t = math.cos(math.radians(56.0))
        sen_t = math.sin(math.radians(56.0))

        def proj(fx, fy):
            dx = fx - w * 0.5
            dfy = fy - h * 0.5
            prof = foco - dfy * sen_t       # acima do centro (dfy<0) = longe
            if prof < foco * 0.28:
                prof = foco * 0.28
            s = foco / prof
            return (w * 0.5 + dx * s, h * 0.5 + dfy * cos_t * s)

        self._grid_3d(w, h, X, Y, XL, YL, proj)
        self._draw_roads_reais(w, h, X, Y, XL, YL, proj=proj)

        pts = self._route["points"]
        self._pts = pts
        self._xy = [(X(p["lon"]), Y(p["lat"])) for p in pts]
        if self._xy_estrada:
            traco = [proj(X(lon), Y(lat)) for lon, lat in self._xy_estrada]
        else:
            traco = [proj(X(p["lon"]), Y(p["lat"])) for p in pts]
        self._xy_traco_px = traco

        flat = [c for pt in traco for c in pt]
        if len(flat) >= 4:
            foto = self._foto_rota(traco, w, h)
            if foto is not None:
                self.create_image(0, 0, image=foto, anchor="nw")
            else:
                n = len(traco) - 1
                for i in range(n):
                    t = (i + 0.5) / max(1, n)
                    color = (T.mix(T.GREEN, T.AMBER, t * 2.2) if t < 0.45
                             else T.mix(T.AMBER, T.ORANGE, (t - 0.45) * 1.9))
                    self.create_line(*traco[i], *traco[i + 1], fill=color, width=3,
                                     capstyle="round", joinstyle="round")

        # cidades, pontos e etiquetas nas posicoes projectadas
        for c in self._cities:
            x, y = proj(X(c["lon"]), Y(c["lat"]))
            if not (-30 <= x <= w + 30 and -30 <= y <= h + 30):
                continue
            r = 1.8 if c["tier"] == 3 else 1.3 if c["tier"] == 2 else 1.0
            self.create_oval(x - r, y - r, x + r, y + r,
                             fill=T.mix(self._bg, T.MUTED, 0.28), outline="")
        xy3 = [proj(X(p["lon"]), Y(p["lat"])) for p in pts]
        self._draw_points(pts, xy3, w)
        self._draw_labels(pts, xy3, w, h)
        self._draw_chrome(w, h)

    def _grid_3d(self, w, h, X, Y, XL, YL, proj):
        """Grelha de coordenadas em polilinhas projectadas (curvam na 3D)."""
        ppd = abs(X(1.0) - X(0.0))
        step = GRID_STEPS[-1]
        for cand in GRID_STEPS:
            if cand * ppd >= 62:
                step = cand
                break
        lon0, lon1 = sorted((XL(24), XL(w - 24)))
        lat0, lat1 = sorted((YL(h - 40), YL(40)))
        n = 14
        cor = T.mix(self._bg, "#ffffff", 0.026)
        cor_txt = T.mix(self._bg, T.DIM, 0.75)
        lon = math.floor(lon0 / step) * step
        while lon <= lon1:
            pts_px = [proj(X(lon), Y(lat0 + (lat1 - lat0) * i / n)) for i in range(n + 1)]
            plano = [c for pt in pts_px for c in pt]
            self.create_line(*plano, fill=cor)
            lx, ly = pts_px[0]
            if 24 <= lx <= w - 24:
                self.create_text(lx, max(14, ly - 10),
                                 text=f"{abs(lon):.0f}°{'E' if lon >= 0 else 'W'}",
                                 fill=cor_txt, font=T.font(7))
            lon += step
        lat = math.floor(lat0 / step) * step
        while lat <= lat1:
            pts_px = [proj(X(lon0 + (lon1 - lon0) * i / n), Y(lat)) for i in range(n + 1)]
            plano = [c for pt in pts_px for c in pt]
            self.create_line(*plano, fill=cor)
            lx, ly = pts_px[0]
            if 46 <= ly <= h - 48:
                self.create_text(max(10, lx), ly - 7, anchor="w",
                                 text=f"{abs(lat):.0f}°{'N' if lat >= 0 else 'S'}",
                                 fill=cor_txt, font=T.font(7))
            lat += step

    def _draw_controles(self, w, h):
        """Botoes de GPS no canto inferior direito: +, -, 3D e reenquadrar."""
        self._ctl_boxes = []
        self._ctl_zones = []
        botoes = (("mais", "+"), ("menos", "–"), ("tresd", "3D"), ("reset", "↺"))
        x = w - 30
        y = h - 84
        for qual, simbolo in botoes:
            ativo = qual == "tresd" and self._tres_d
            hov = self._ctl_hover == qual
            fundo = T.mix(self._bg, T.AMBER, (0.22 if ativo else 0.05) + (0.14 if hov else 0.0))
            borda = (T.mix(self._bg, T.AMBER, 0.55) if (ativo or hov)
                     else T.mix(self._bg, "#ffffff", 0.10))
            cor = T.AMBER2 if (ativo or hov) else T.mix(self._bg, T.MUTED, 0.95)
            tags = ("ctl", "ctl_" + qual)
            self.create_oval(x - 14, y - 14, x + 14, y + 14, fill=fundo,
                             outline=borda, width=1.2 + (0.5 if hov else 0), tags=tags)
            self.create_text(x, y + (0.5 if qual == "tresd" else 0), text=simbolo,
                             fill=cor, font=T.font(8.5, "bold"), tags=tags)
            caixa = (x - 16, y - 16, x + 16, y + 16)
            self._ctl_boxes.append(caixa)
            self._ctl_zones.append(caixa + (qual,))
            y -= 37
        # nivel de zoom logo acima do ultimo botao: da a ler que a roda e os
        # botoes mexem na escala (sem isto, o zoom parecia nao fazer nada)
        try:
            pct = int(round(self._zoom * 100))
        except Exception:
            pct = 100
        self.create_text(w - 30, h - 56, text=f"{pct}%", anchor="n",
                         fill=T.mix(self._bg, T.MUTED, 0.85), font=T.mono_font(7.5, "bold"),
                         tags="ctl")

    # ------------------------------------------------- estradas reais (HaulMP)
    def _draw_roads_reais(self, w, h, X, Y, XL, YL, proj=None):
        proj = proj or (lambda lon, lat: (X(lon), Y(lat)))
        """Estradas verdadeiras do ETS2 (tiles vectoriais do HaulMP) por baixo.

        Os tracos passam pela mesma projecao X/Y da rota, por isso o assente
        e milimetrico. Os tiles chegam em fio de fundo: quem falta pede-se e
        a vista repinta sozinha quando a materia chega (nunca bloqueia).
        """
        provider = self._estradas
        if provider is None or not self._route:
            return
        ppd = abs(X(1.0) - X(0.0))
        if ppd <= 0:
            return
        try:
            z = int(round(math.log2(max(1e-6, ppd * 360.0 / 220.0))))
        except ValueError:
            z = 9
        z = max(4, min(gamemap.MAX_ZOOM_SERVIDO, z))
        lon0, lon1 = sorted((XL(0), XL(w)))
        lat0, lat1 = sorted((YL(0), YL(h)))
        caixa = provider.tiles_of(lon0 - 0.06, lon1 + 0.06, lat0 - 0.06, lat1 + 0.06, z)
        while len(caixa) > 30 and z > 4:
            z -= 1
            caixa = provider.tiles_of(lon0 - 0.06, lon1 + 0.06, lat0 - 0.06, lat1 + 0.06, z)
        if not caixa:
            return
        tiles = []
        prontos = []
        faltam = False
        for tx, ty in caixa:
            geoms = provider.peek(z, tx, ty, disco=False)  # so memoria: nunca trava
            if geoms:
                tiles.append(geoms)
                prontos.append((z, tx, ty))
            else:
                faltam = True
                provider.request(z, tx, ty)
        self._base_pendente = faltam
        if not tiles:
            self._armar_poll()
            return
        estradas, _, _ = gamemap.collect(tiles)
        sig = (w, h, z, round(self._zoom, 3), int(self._pan[0]), int(self._pan[1]),
               self._tres_d, tuple(prontos))
        foto = self._foto_estradas(w, h, proj, estradas, sig)
        if foto is not None:
            self.create_image(0, 0, image=foto, anchor="nw", tags="estradas")
        else:
            # sem motor grafico: traco direto no Tk, mas com teto de aneis
            # (sem teto, um mapa denso criava milhares de itens e travava)
            n_aneis = sum(len(aneis) for _, aneis in estradas)
            if n_aneis > 150:
                if faltam:
                    self._armar_poll()
                return
            bg = self._bg
            for cls, aneis in estradas:
                mistura, largura = ESTILO_ESTRADAS.get(cls, (0.09, 1.0))
                cor = T.mix(bg, "#ffffff", mistura)
                for anel in aneis:
                    if len(anel) < 2:
                        continue
                    plano = [c for lon, lat in anel for c in proj(lon, lat)]
                    self.create_line(*plano, fill=cor, width=largura, capstyle="round",
                                     joinstyle="round", tags="estradas")
        if faltam:
            self._armar_poll()

    def _foto_estradas(self, w, h, proj, estradas, sig):
        """Estradas reais numa unica imagem GDI+ (antialiasing e custo zero).

        As vias corretas trazem milhares de tracos: item a item no Tk isso
        bloqueava a interface a cada repintura. A imagem fica em cache pela
        assinatura da vista (tamanho, zoom e tiles prontos), por isso só
        refaz quando entra material novo no ecrã.
        """
        if not gfx.pronto():
            return None
        if getattr(self, "_estradas_chave", None) == sig:
            return getattr(self, "_estradas_foto", None)
        # os tiles chegam aos poucos: reconstruir a foto a cada chegada
        # custa ~0,3 s no motor — so reconstroi no fim da fornada, ou no
        # maximo a cada 1,5 s enquanto esta a chegar
        agora = time.time()
        se = getattr(self, "_estradas_quando", 0.0)
        if agora - se < 1.5 and self._base_pendente:
            return getattr(self, "_estradas_foto", None)
        # tudo numa lista por classe: um unico comando "forma" por classe
        # (milhares de tracos item a item eram milhares de idas-e-vindas)
        por_classe = {}
        for cls, aneis in estradas:
            if cls not in ESTILO_ESTRADAS:
                continue
            partes = por_classe.setdefault(cls, [[]])
            lote = partes[-1]
            for anel in aneis:
                if len(anel) < 2:
                    continue
                pts = []
                ult = None
                for lon, lat in anel:
                    x, y = proj(lon, lat)
                    if ult is not None and abs(x - ult[0]) < 1.2 and abs(y - ult[1]) < 1.2:
                        continue
                    pts.append((x, y))
                    ult = (x, y)
                if len(pts) < 2:
                    continue
                if len(lote) >= 1200:      # comando gigante e lento no motor
                    lote = []
                    por_classe[cls].append(lote)
                lote.append("M %.1f %.1f" % pts[0]
                           + "".join(" L %.1f %.1f" % p for p in pts[1:]))
        lista = []
        for cls, lotes in por_classe.items():
            mistura, largura = ESTILO_ESTRADAS[cls]
            cor = T.mix(self._bg, "#ffffff", mistura)
            for lote in lotes:
                if lote:
                    # espaco entre aneis: sem ele, o ultimo numero cola ao
                    # "M" do anel seguinte ("225.9M") e o motor rejeita o lote
                    lista.append(("forma", " ".join(lote), None, cor, largura))
        if not lista:      # nenhuma via visivel: grava o vazio e nao repete
            self._estradas_chave = sig
            self._estradas_foto = None
            return None
        foto = gfx.gerar_quadro(lista, w, h)
        if foto is None:
            return None
        self._estradas_chave = sig
        self._estradas_foto = foto
        self._estradas_quando = agora
        return foto

    def _armar_poll(self):
        if self._poll_id is not None:
            return
        try:
            self._poll_id = self.after(380, self._poll_estradas)
        except tk.TclError:
            self._poll_id = None

    def _poll_estradas(self):
        self._poll_id = None
        try:
            if not self.winfo_exists() or self._estradas is None or not self._route:
                return
        except tk.TclError:
            return
        if getattr(self, "_base_pendente", False):
            self._draw()

    # ------------------------------------------------ traco sobre as estradas
    def _lancar_tracado(self):
        """Constroi, em fio de fundo, o traco da rota por cima das estradas."""
        if self._estradas is None or not self._route:
            return
        pontos = [(p["lon"], p["lat"]) for p in self._route["points"]
                  if p.get("kind") != "via" or p.get("stop") or p.get("forced")]
        if len(pontos) < 2:
            return
        self._estrada_gen += 1
        t = threading.Thread(target=self._tracar_estrada,
                             args=(self._estrada_gen, self._route.get("id"), pontos),
                             daemon=True)
        self._estrada_worker = t
        t.start()
        self._armar_pump()

    def _armar_pump(self):
        """Bombeia os resultados do fio para o fio do Tk (padrao da casa:
        fila + polling, nunca chamadas ao Tk a partir de outro fio)."""
        if self._estrada_pump is not None:
            return
        try:
            self._estrada_pump = self.after(150, self._pump_estrada)
        except tk.TclError:
            self._estrada_pump = None

    def _pump_estrada(self):
        self._estrada_pump = None
        try:
            vivo = self.winfo_exists()
        except tk.TclError:
            return
        if not vivo:
            return
        servido = False
        while True:
            try:
                gen, rota_id, linha = self._estrada_q.get_nowait()
            except queue.Empty:
                break
            servido = True
            self._estrada_pronta(gen, rota_id, linha)
        worker_vivo = self._estrada_worker is not None and self._estrada_worker.is_alive()
        if servido or worker_vivo:
            self._armar_pump()

    def _tracar_estrada(self, gen, rota_id, pontos):
        """Fio de fundo: espera os tiles, monta o grafo e calcula o traco."""
        provider = self._estradas
        if provider is None:
            return
        lons = [p[0] for p in pontos]
        lats = [p[1] for p in pontos]
        margem = 0.08
        z, caixa = 4, []
        for zz in range(gamemap.MAX_ZOOM_SERVIDO, 3, -1):
            caixa = gamemap.tiles_for(min(lons) - margem, max(lons) + margem,
                                      min(lats) - margem, max(lats) + margem, zz)
            if len(caixa) <= 30:
                z = zz
                break
        if not caixa:
            return
        prazo = time.time() + 30.0
        geoms = []
        for tx, ty in caixa:
            g = provider.get(z, tx, ty)
            while g is None and time.time() < prazo:
                provider.request(z, tx, ty)
                time.sleep(0.3)
                if gen != self._estrada_gen:
                    return
                g = provider.get(z, tx, ty)
            if gen != self._estrada_gen:
                return
            geoms.append(g)
        rede = roadnet.construir(geoms)
        if rede.total_nos() < 20:
            return
        linha = roadnet.traco_na_estrada(rede, pontos)
        if linha is None or len(linha) < 2:
            return
        self._estrada_q.put((gen, rota_id, linha))

    def _estrada_pronta(self, gen, rota_id, linha):
        if gen != self._estrada_gen or not self._route or self._route.get("id") != rota_id:
            return
        comp = [0.0]
        for (a, b) in zip(linha, linha[1:]):
            comp.append(comp[-1] + roadnet.km_entre(a[0], a[1], b[0], b[1]))
        self._xy_estrada = linha
        self._comp_estrada = comp
        self._traco_gen += 1
        self._draw()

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
        comp = self._comp_estrada
        traco = getattr(self, "_xy_traco_px", None)
        if comp and traco and len(comp) >= 2 and len(traco) == len(comp):
            # sobre as estradas reais: o marcador anda pelo comprimento real da via
            alvo = self._progress * comp[-1]
            for i in range(len(comp) - 1):
                if comp[i] <= alvo <= comp[i + 1] or i == len(comp) - 2:
                    t = (alvo - comp[i]) / max(1e-6, comp[i + 1] - comp[i])
                    x = traco[i][0] + (traco[i + 1][0] - traco[i][0]) * t
                    y = traco[i][1] + (traco[i + 1][1] - traco[i][1]) * t
                    self._marker_pos = (x, y)
                    break
            else:
                return
            ring = self.create_oval(x - 8, y - 8, x + 8, y + 8, fill="",
                                    outline=T.mix(self._bg, T.CYAN, 0.55), tags="mk")
            dot = self.create_oval(x - 4.2, y - 4.2, x + 4.2, y + 4.2, fill=T.CYAN,
                                   outline=self._bg, width=1.4, tags="mk")
            self._marker_items = [ring, dot]
            return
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