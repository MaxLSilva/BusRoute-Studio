"""Mapa interativo reutilizavel (arrastar, zoom, cidades, rota e jogadores ao vivo)."""
from __future__ import annotations

import math
import time
import tkinter as tk

from busroute import gamemap, geodata

try:
    from PIL import Image, ImageChops, ImageDraw, ImageTk
except Exception:          # sem Pillow: a agua fica com a mancha cinzenta
    Image = ImageChops = ImageDraw = ImageTk = None

from . import theme as T

BG = "#070b11"
MAX_PPD = 400.0

# Paleta do mapa do HaulMP (map-style.js): o "fundo" do estilo e o proprio
# terreno, sem poligonos de terra/agua nos tiles do jogo. Usar as mesmas
# cores faz o nosso mapa parecer o original, com as estradas em bege.
MAP_BG = "#272c2e"
LAND_FILL = "#3a4043"
# Camadas estaticas do estilo do site (live-map.js): a terra e o proprio fundo,
# a agua e um poligono #18252c e as fronteiras tracejadas #5b6669 a 40%.
WATER_FILL = "#18252c"
BORDER_COLOR = "#5b6669"
BORDER_DASH = (4, 3)
# Cores do site (exactas). Os tracos sao mais finos que no browser porque a
# vista por omissao cobre 12 graus de latitude: com a largura do site a Europa
# ficava com uma mancha amarela em vez de um mapa.
ROAD_COLORS = {
    "freeway": "#dfc071",
    "divided": "#c1ab73",
    "local": "#ae9e75",
}
ROAD_WIDTH = {"freeway": 1.15, "divided": 0.95, "local": 0.75}
ROAD_CASE = "#161b1d"
FERRY_COLOR = "#71aabc"

# Numero maximo de vias (polylines) desenhadas na camada de base. O Tk paga
# por item a cada update, por isso poucas polylines agrupadas por estilo valem
# muito mais do que milhares de segmentos soltos.
# custo de repintura do fundo medido aqui: ~0,075 ms por item de linha. Este
# orcamento de pontos mantem o mapa abaixo dos ~12 ms por frame a 60 fps.
BASE_POINT_BUDGET = 4000
DEBUG_BASE = False
# Acima deste numero de simbolos iguais desenham-se num unico caminho.
POLY_BATCH = 24
# Os tiles da HaulMP so existem ate ao zoom 9-10; abaixo disso nao ha nada a
# filtrar. Acima, os tiles ja so trazem ruas pequenas: corta-se o excesso.
ROAD_MIN_LEN = {6: 0.02, 7: 0.008, 8: 0.003, 9: 0.0015}
# Uma vista a escala da Europa pede ~40 tiles; sem este limite o mapa ficava
# sem estradas para sempre por so ter em cache uma parte deles.
TILE_REQUEST_MAX = 28
# zoom maximo servido pela HaulMP (acima deste os tiles vem vazios)
TILE_ZOOM_MAX = 9
# os tiles so trazem vias a partir deste zoom; abaixo disso a camada base usa-o
TILE_ZOOM_ROADS = 6
# zoom maximo dos tiles usados como silhueta da terra firme (so tem vias de pais)
LAND_ZOOM_MAX = 4


def _kind_color(kind):
    if kind == "acidente":
        return T.RED
    if kind == "policia":
        return T.CYAN
    if kind == "obras":
        return T.AMBER
    if kind == "detritos":
        return T.VIOLET
    return T.MUTED


def _toca_caixa(anel, lon0, lat0, lon1, lat1):
    """Algum ponto do anel (lon, lat) cai na caixa pedida?"""
    for lon, lat in anel:
        if lon0 <= lon <= lon1 and lat0 <= lat <= lat1:
            return True
    return False


def _toca_vista(xy, x0, y0, x1, y1):
    """Algum ponto dentro da caixa (com margem) em pontos de ecrã?"""
    for i in range(0, len(xy), 2):
        x, y = xy[i], xy[i + 1]
        if x0 <= x <= x1 and y0 <= y <= y1:
            return True
    return False


def _quebra_saltos(xy, passo):
    """Parte uma polyline nos segmentos seguidos que não tenham saltos.

    Um "salto" e um segmento mais longo do que a vista: nos tiles de escala
    de pais ha aneis que ligam pontos distantes da Europa num traco só, e o
    Tk desenhava-os como linhas rectas por cima do mapa.
    """
    n = len(xy) // 2
    if n < 2:
        return []
    limite = passo * passo
    trocos = []
    atual = [xy[0], xy[1]]
    xa, ya = xy[0], xy[1]
    for i in range(1, n):
        x, y = xy[i * 2], xy[i * 2 + 1]
        dx, dy = x - xa, y - ya
        if dx * dx + dy * dy > limite:
            if len(atual) >= 4:
                trocos.append(atual)
            atual = [x, y]
        else:
            atual.append(x)
            atual.append(y)
        xa, ya = x, y
    if len(atual) >= 4:
        trocos.append(atual)
    return trocos


def _ring_len_segmentos(xy):
    """Comprimento (graus) de uma polyline já em pontos de ecrã?"""
    total = 0.0
    for i in range(2, len(xy), 2):
        total += math.hypot(xy[i] - xy[i - 2], xy[i + 1] - xy[i - 1])
    return total


def _flat_paths(cuts):
    """Junta varios trocos num unico caminho de pontos para um só item do Tk.

    Entre trocos repete-se o ultimo ponto: o Tk não desenha segmentos de
    comprimento zero, logo as linhas não saltam de um troco para outro.
    """
    flat = []
    for cut in cuts:
        if len(cut) < 4:
            continue
        if flat:
            flat.extend(flat[-2:])
        flat.extend(cut)
    return flat


class _Lote:
    """Abre um lote de comandos de canvas (um só envio ao Tk no fim).

    O Tkinter manda cada create_* numa chamada propria ao interpretador Tcl e
    espera resposta: 600 itens de uma vez custavam mais de segundo. Dentro do
    lote, os create_* vão sem esperar resposta, e o Tk devolve nomes pelo pixmap
    dos itens.

    Todo comando que devolva um valor (itemcget, coords, find_withtag...) tem
    de fechar o lote primeiro: por isso _dot, _ring, _polys e _draw_base
    chamam "tk.call(self._w, '') ". O lote fica encaixado, para o _draw_live
    poder abrir o seu dentro de um eventual lote maior.
    """

    def __init__(self, canvas):
        self.cv = canvas

    def __enter__(self):
        cv = self.cv
        cv.tk.call(cv._w, "")
        self.antes = cv.tk.eval("tk::canvas::NestedItem %s" % cv._w)
        cv.tk.call(cv._w, "")
        cv.tk.call(cv._w, "nested on")
        return self

    def __exit__(self, *exc):
        cv = self.cv
        try:
            cv.tk.call(cv._w, "")
            cv.tk.call(cv._w, "nested off")
        except tk.TclError:
            pass
        return False


def _disco(x, y, r, lados=10):
    """Vertices de um pequeno circulo (as bolhas não precisam de ser ovais)."""
    pts = []
    for k in range(lados):
        a = 2.0 * math.pi * k / lados
        pts.append(x + r * math.cos(a))
        pts.append(y + r * math.sin(a))
    return pts


def _tile_origin(z, x, y):
    """Canto noroeste do tile (lon, lat) para recortar os tiles fora da vista."""
    n = float(2 ** z)
    lon = x / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * y / n))))
    return lon, lat


def _fita(anel, x0, y0, x1, y1, proj, meia=2.0):
    """Troco de via como um poligono com espessura, pronto para o Tk.

    Um traco de 1 px virava um poligono de area nula quando se fechava o anel
    (as fronteiras e as vias iam de par em par). Aqui o troco avanca meia
    largura para cada lado: a mancha de terra fica com a forma da rede de
    estradas, tal como o servico a desenha.
    """
    visivel = []
    dentro = []
    ult = None
    for lon, lat in anel:
        x = proj(lon, lat)
        if ult is not None and abs(x[0] - ult[0]) < 1.0 and abs(x[1] - ult[1]) < 1.0:
            continue
        ult = x
        if x0 - meia <= x[0] <= x1 + meia and y0 - meia <= x[1] <= y1 + meia:
            dentro = True
            visivel.append(x)
        elif dentro:
            break                       # o troco saiu da vista
    if len(visivel) < 2:
        return []
    largura = max(1.0, min(4.0, 2400.0 / max(1, len(visivel))))
    esquerda, direita = [], []
    n = len(visivel)
    for i, (px, py) in enumerate(visivel):
        ax, ay = visivel[max(0, i - 1)]
        bx, by = visivel[min(n - 1, i + 1)]
        dx, dy = bx - ax, by - ay
        tam = math.hypot(dx, dy)
        if tam < 0.5:
            continue
        nx, ny = -dy / tam * largura, dx / tam * largura
        esquerda.extend((px + nx, py + ny))
        direita.extend((px - nx, py - ny))
    direita.reverse()
    return [esquerda + direita]


def _ring_len(ring):
    """Comprimento do anel em graus (para ordenar vias por importancia)."""
    total = 0.0
    px, py = ring[0]
    for lon, lat in ring[1:]:
        dl = lon - px
        db = lat - py
        total += math.hypot(dl, db)
        px, py = lon, lat
    return total


def _ring_size(ring):
    """Extensao (graus) do menor retangulo que contem o anel."""
    lon0 = lat0 = 1e9
    lon1 = lat1 = -1e9
    for lon, lat in ring:
        if lon < lon0: lon0 = lon
        if lon > lon1: lon1 = lon
        if lat < lat0: lat0 = lat
        if lat > lat1: lat1 = lat
    return max(lon1 - lon0, lat1 - lat0)


def _clip_line(xy, x0, y0, x1, y1):
    """Corta a polyline ao rectangulo visivel: lista de segmentos continuos.

    Cada troco que entra no ecrã e devolvido separado e vai buscar o ultimo
    ponto de fora de cada lado. Sem isto os tracos de fora do ecrã acabavam
    todos colados ao bordo e desenhavam linhas rectas por cima do mapa.
    """
    if x0 > x1:
        x0, x1 = x1, x0
    if y0 > y1:
        y0, y1 = y1, y0
    n = len(xy) // 2
    if n < 2:
        return []
    xs = xy[0::2]
    ys = xy[1::2]
    if min(xs) > x1 or max(xs) < x0 or min(ys) > y1 or max(ys) < y0:
        return []
    runs = []
    run = None
    prev = None
    for i in range(n):
        if x0 <= xs[i] <= x1 and y0 <= ys[i] <= y1:
            if run is None:
                run = []
                if prev is not None:
                    run.append(prev)          # contexto: de onde a via entrou
            run.append((xs[i], ys[i]))
        else:
            if run is not None:
                run.append((xs[i], ys[i]))
                runs.append(run)
                run = None
            prev = (xs[i], ys[i])
    if run is not None:
        runs.append(run)
    return [r for r in runs if len(r) >= 2]


class BaseMap(tk.Canvas):
    """Canvas de mapa: projecao, paneo, zoom, cidades, rota e camada ao vivo."""

    def __init__(self, master, cities=(), bg=BG, on_city=None, on_blank=None,
                 cursor="fleur", **kw):
        kw.setdefault("width", 120)
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, cursor=cursor, **kw)
        self._bg = bg
        self.cities = list(cities)
        self._filtered = list(self.cities)
        self.route = None
        self.marker = None
        self.players = []
        self.events = []
        self.own = set()
        self.selected = None
        self.on_city = on_city
        self.on_blank = on_blank
        self.on_view_change = None
        self.on_select = None
        self._cx = 60.0
        self._cy = 60.0
        self._ppd = 9.0
        self._ox, self._oy = 9.5, 49.0
        self._hover_city = None
        self._hover_player = None
        self._drag = None
        self._moved = False
        self._fitted = False
        self._anim = None
        self._stopped = False
        self.basemap = None          # fornecedor de tiles (busroute.gamemap)
        self.show_roads = True
        self.show_water = True
        self.show_borders = True
        self.show_live = True
        self.show_events = True
        self._base_items = []
        self._base_key = None
        self._base_pendente = True   # ainda faltam tiles desta vista
        self._base_mira = None
        self._base_count = 0
        self._bg_item = None
        self._base_zoom = -1
        self._base_repush = None
        self._geo_items = []         # agua e fronteiras (dados estaticos do site)
        self._geo_key = None
        self._geo_img = None         # imagem da agua (o canvas nao a retem)
        self._geo_tried = set()
        self._land_items = []        # mancha de terra (agua sobre a terra firme)
        self._land_key = None
        self._land_mira = None       # vista para que se tentou a mancha
        self._land_ultima = 0.0      # instante da ultima tentativa
        self._land_falhas = 0
        self._land_tried = set()
        self._land_tries = 0
        self._base_cities = []
        self._cities_drawn = False
        self._cities_key = None
        self._own_city_shown = None
        self._live_sig = None
        self._widths = {}
        self.current = None
        self.highlight = []
        self.numbered = False
        self.pulse = 0.0
        self._live_dirty = False
        self.bind("<Configure>", self._on_conf)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag_motion)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda e: self._clear_hover())
        self.bind("<MouseWheel>", self._wheel)
        self.bhover = None
        self._hover_em = 0.0        # quando o rato mexeu pela ultima vez no mapa
        self.bind("<Enter>", lambda e: self.bhover_armar())

    def destroy(self):
        """Cancela os temporizadores do mapa antes de o widget desaparecer."""
        self._stopped = True
        for attr in ("_base_repush", "_anim"):
            ident = getattr(self, attr, None)
            if ident:
                try:
                    self.after_cancel(ident)
                except Exception:
                    pass
                setattr(self, attr, None)
        try:
            super().destroy()
        except tk.TclError:
            pass

    # --------------------------------------------------------------- geometria
    def _proj(self, lon, lat):
        return (self._cx + (lon - self._ox) * self._ppd,
                self._cy - (lat - self._oy) * self._ppd)

    def _unproj(self, x, y):
        return (self._ox + (x - self._cx) / self._ppd,
                self._oy - (y - self._cy) / self._ppd)

    def _on_conf(self, _event=None):
        # so ajusta de novo se a janela crescer muito; evita saltos ao arrastar
        w, h = self.winfo_width(), self.winfo_height()
        if not self._fitted and w > 120 and h > 120:
            self.fit()
            return
        self._sync_center()
        self._draw()

    def _sync_center(self):
        self._cx = max(20, self.winfo_width()) / 2.0
        self._cy = max(20, self.winfo_height()) / 2.0

    def fit(self, cities=None):
        cities = list(cities or self.cities)
        w, h = self.winfo_width(), self.winfo_height()
        if w < 60 or h < 60 or not cities:
            return
        lons = [c["lon"] for c in cities]
        lats = [c["lat"] for c in cities]
        self._sync_center()
        span_x = max(0.6, max(lons) - min(lons))
        span_y = max(0.6, max(lats) - min(lats))
        self._ppd = max(1.6, min(MAX_PPD, min(w * 0.92 / span_x, h * 0.84 / span_y)))
        self._ox = (min(lons) + max(lons)) / 2.0
        self._oy = (min(lats) + max(lats)) / 2.0
        self._fitted = True
        self._draw()
        self._notify()

    def center_on(self, lon, lat, ppd=None):
        if ppd:
            self._ppd = max(1.6, min(MAX_PPD, ppd))
        self._ox, self._oy = lon, lat
        self._draw()
        self._notify()

    def zoom_by(self, factor, ax=None, ay=None):
        ax = self._cx if ax is None else ax
        ay = self._cy if ay is None else ay
        before = self._unproj(ax, ay)
        self._ppd = max(1.6, min(MAX_PPD, self._ppd * factor))
        after = self._unproj(ax, ay)
        self._ox += before[0] - after[0]
        self._oy += before[1] - after[1]
        self._draw()
        self._notify()

    def _notify(self):
        if self.on_view_change:
            self.on_view_change()

    # ------------------------------------------------------------------ dados
    def set_cities(self, cities):
        self.cities = list(cities)
        self._filtered = list(self.cities)
        self._draw()

    def set_filter(self, query):
        q = (query or "").strip().lower()
        self._filtered = [c for c in self.cities
                          if not q or q in c["name"].lower() or q in c["country"].lower()
                          or c["cc"].lower() == q]
        if q and self._filtered:
            self.center_on(self._filtered[0]["lon"], self._filtered[0]["lat"],
                           max(self._ppd, 14.0))
        else:
            self._draw()
        return len(self._filtered)

    def set_selected(self, cid):
        self.selected = cid

    def set_current(self, cid):
        self.current = cid

    def set_highlight(self, ids, numbered=False):
        self.highlight = [i for i in ids]
        self.numbered = numbered

    def set_route(self, route):
        self.route = route
        self._draw()

    # -------------------------------------------------------------- mapa real
    def attach_basemap(self, provider, refresh_ms=420):
        """Liga o fornecedor de estradas reais (busroute.gamemap)."""
        self.basemap = provider
        if refresh_ms:
            self._schedule_basemap(min(refresh_ms, 120))

    def _schedule_basemap(self, ms=420):
        """Marca quando a proxima vista nova vai buscar tiles ao disco.

        Entre dois redesenhos nada muda e o Tk paga cada pedido; mas a primeira
        vista depois de abrir o mapa esperava 240 ms com o ecrã vazio. Por isso
        a demora e curta enquanto faltam tiles para desenhar e cresce depois.
        """
        if self._base_repush is not None:
            try:
                self.after_cancel(self._base_repush)
            except Exception:
                pass
        ms = min(ms, 90) if self._base_repush is not None and self._base_pendente else ms
        self._base_repush = self.after(ms, self._poll_basemap)

    def _poll_basemap(self):
        self._base_repush = None
        if not self.winfo_exists() or not self.basemap:
            return
        self._ensure_basemap()
        self._ensure_geo()
        # Redesenha sempre: cada camada compara a sua chave e so pinta quando
        # aparece materia nova (tiles que chegaram, vista nova, agua do site).
        self._draw_geo()
        self._draw_land(max(1, self.winfo_width()), max(1, self.winfo_height()))
        self._draw_base()
        self._schedule_basemap(60 if self._base_pendente else 420)

    # ------------------------------------------- agua e fronteiras (site)
    def _simplifica(self, pontos, x0, y0, x1, y1, meia, recortar=True):
        """Pontos sem os que distam menos de 1 px do anterior.

        Com ``recortar`` falso não se descartam os vertices fora da vista: num
        poligono isso cortava o anel em arcos soltos e o Tk fechava cada arco
        com uma aresta inventada (as cunhas azuis do mar).
        """
        saida = []
        ult_x = ult_y = None
        for lon, lat in pontos:
            x = self._cx + (lon - self._ox) * self._ppd
            y = self._cy - (lat - self._oy) * self._ppd
            if ult_x is not None and abs(x - ult_x) < 1.0 and abs(y - ult_y) < 1.0:
                continue
            if recortar and not (x0 - meia <= x <= x1 + meia
                                 and y0 - meia <= y <= y1 + meia):
                continue
            saida.append(x)
            saida.append(y)
            ult_x, ult_y = x, y
        # O Tk exige pares x,y: garante sempre um numero par de coordenadas
        if len(saida) % 2:
            saida.pop()
        return saida

    def _pintar_agua(self, poligonos, w, h):
        """Agua como no site: regra par/impar sobre a silhueta da terra.

        O water.geojson tem uma unica feicao com 285 aneis: o mar do mundo e,
        como buracos, as ilhas e os continentes. Como poligonos do Tk os aneis
        não tem furos e o mar tapava a Europa. Pinta-se uma mascara de 1 bit
        (o XOR alterna agua e terra a cada anel, tal como o canvas do site faz
        com o par/impar) e a mascara vai para o canvas como uma imagem só.

        Devolve (imagem, largura, altura) ou None se a vista não tem mar.
        """
        if Image is None:
            return None
        lon0, lat1 = self._unproj(-2, -2)
        lon1, lat0 = self._unproj(w + 2, h + 2)
        cx, cy = self._cx, self._cy
        ppd, ox, oy = self._ppd, self._ox, self._oy
        mascara = Image.new("1", (w, h), 0)
        for grupo in poligonos or ():
            if not grupo or not _toca_caixa(grupo[0], lon0, lat0, lon1, lat1):
                continue                     # fora da vista: nem se projeta
            for anel in grupo:
                # cada anel pinta-se so no seu retangulo: a costa com 9000
                # pontos pintada na tela inteira custava centenas de ms
                px = [cx + (x - ox) * ppd for x, _lat in anel]
                py = [cy - (lat - oy) * ppd for _lon, lat in anel]
                x0 = max(0, int(min(px)) - 2)
                x1 = min(w, int(max(px)) + 3)
                y0 = max(0, int(min(py)) - 2)
                y1 = min(h, int(max(py)) + 3)
                if x1 <= x0 or y1 <= y0:
                    continue
                camada = Image.new("1", (x1 - x0, y1 - y0), 0)
                ImageDraw.Draw(camada).polygon(
                    [(x - x0, y - y0) for x, y in zip(px, py)], fill=1)
                regiao = mascara.crop((x0, y0, x1, y1))
                mascara.paste(ImageChops.logical_xor(regiao, camada), (x0, y0))
        caixa = mascara.getbbox()
        if not caixa:
            return None
        agua, fundo = _rgb(WATER_FILL), _rgb(MAP_BG)
        restante = tuple(max(0, min(255, round(255 * (a / 255.0) ** 2.2 -
                                             b * (1 - (a / 255.0) ** 2.2))))
                         for a, b in zip(agua, fundo))
        if restante == fundo:
            return None                      # sem contraste: fica a mancha cinzenta
        cinza = mascara.convert("L")
        if cinza.getpixel((0, 0)):
            cinza = ImageChops.invert(cinza)     # o canto e terra: inverte
        # (1-t)^2 da o tom da mascara: no site o Tk separa as cores em srgb
        cinza = cinza.point(lambda t: min(255, round(
            255 * (1 - math.sqrt(1 - t / 255.0)))))
        # sem Pillow o Tk nao aceita a imagem: devolve None e a mancha do jogo
        if ImageTk is None:
            return None
        return ImageTk.PhotoImage(cinza, master=self), w, h


    def _draw_land(self, w, h):
        """Terra firme tal como o site a pinta.

        O servico de tiles da HaulMP não tem poligonos de continentes: os tiles
        de zoom baixo (3 a 6) trazem apenas as vias a escala de pais, que no
        servico fazem de silhueta da terra firme. São essas que se desenham aqui
        como mancha, por baixo da agua, das fronteiras e das estradas.

        """
        proj = self._proj
        x0, y0, x1, y1 = -30.0, -30.0, w + 30.0, h + 30.0
        lon0, lat1 = self._unproj(x0, y0)
        lon1, lat0 = self._unproj(x1, y1)
        # A agua do site (poligono do mar) deixa a terra a mostra: a mancha do
        # jogo so e necessaria enquanto o water.geojson nao tiver chegado.
        if self.show_water and geodata.aneis_agua():
            if self._land_items:
                self._drop_land()
            return
        mira = (round(self._ppd, 3), round(self._ox, 3), round(self._oy, 3), w, h)
        agora = time.time()
        if mira != self._land_mira:
            self._land_mira = mira
            self._land_falhas = 0
        elif agora - self._land_ultima < 0.4:
            return                       # vista parada: nao repete o trabalho
        self._land_ultima = agora
        zoom = min(self._terreno_zoom(), LAND_ZOOM_MAX)
        while zoom >= 3:
            boxes = gamemap.tiles_for(lon0 - 0.06, lon1 + 0.06, lat0 - 0.06, lat1 + 0.06, zoom)
            chave = (zoom, (lon0, lon1, lat0, lat1))
            if not self.basemap:
                return
            if len(boxes) == 0 or len(boxes) > 64:
                zoom -= 1
                continue
            if not self.basemap.covered(zoom, boxes):
                self._land_falhas += 1
                return                   # sem tiles guardados: espera, sem prender o Tk
            if True:
                t1 = time.time()
                bs = [self.basemap.peek(z, x, y) is not None for x, y in boxes]
                print("byte t1 %.0f" % ((time.time() - t1) * 1000), flush=True)
            tiles = []                   # so os que ja estao em memoria: sem esperas
            for t in boxes:
                data = self.basemap.peek(zoom, t[0], t[1])
                if data is not None:
                    tiles.append(t)
            if len(tiles) < max(1, len(boxes) // 3):
                zoom -= 1                # esse nivel ainda vai a meio: tenta o largo
                continue
            break
        else:
            self._land_falhas += 1
            return
        key = (w, h, round(self._ox, 4), round(self._oy, 4),
               round(self._ppd, 2), zoom, tuple(sorted(t for t in boxes)))
        if key == self._land_key:
            return
        self._land_key = key
        self._land_mancha(tiles, zoom, x0, y0, x1, y1)
        self._land_falhas = 0

    def _drop_land(self):
        """Apaga a mancha do jogo (o mar do site já a substitui)."""
        for item in self._land_items:
            try:
                self.delete(item)
            except tk.TclError:
                pass
        self._land_items = []
        self._land_key = None

    def _land_mancha(self, tiles, zoom, x0, y0, x1, y1):
        """Mancha de terra: cada troco de via um poligono com espessura.

        A silhueta e o fundo do mapa: o servico não tem poligonos de
        continentes, só as vias a escala de pais. Desenhadas com cor de terra,
        debaixo da agua e das fronteiras, dao o mapa do site. Cada troco vai
        num item proprio (ligados num só, os fins de um uniam-se ao inicio do
        seguinte e o Tk enchia de cunhas o espaco entre eles).
        """
        proj = self._proj
        for item in self._land_items:
            try:
                self.delete(item)
            except tk.TclError:
                pass
        self._land_items = []
        mancha = []
        for (tx, ty) in tiles:
            data = self.basemap.peek(zoom, tx, ty)
            if not data:
                continue
            for g in data:
                props = g.get("props") or {}
                if props.get("type") != "road":
                    continue
                cls = props.get("roadType") or "local"
                for ring in g.get("rings") or ():
                    # vias principais mais largas: o mapa do site tem a espessura
                    # certa em qualquer zoom e as autoestradas tambem se veem
                    pontos = _fita(ring, x0, y0, x1, y1, proj,
                                   1.2 if cls == "local" else 1.8)
                    if pontos and len(pontos) >= 6 and _toca_vista(pontos, x0, y0, x1, y1):
                        mancha.append(pontos)
        for pontos in mancha:
            self._land_items.append(self.create_polygon(*pontos, fill=LAND_FILL,
                                                       outline="", tags="land"))
        self.tag_lower("land")

    def _ensure_geo(self):
        """Pede os GeoJSON do site (agua e paises) uma unica vez, em fio."""
        for chave in ("water", "countries"):
            if chave in self._geo_tried or geodata.obter(chave) is not None:
                continue
            self._geo_tried.add(chave)
            geodata.carregar_em_fundo(chave)

    def _draw_geo(self):
        """Camada de agua e fronteiras, igual ao "water"/"borders" do site.

        A agua e uma imagem (ver _pintar_agua) e as fronteiras um unico item
        tracejado: por frame o custo e o de comparar a chave da vista.
        """
        if not (self.show_water or self.show_borders):
            if self._geo_items:
                self._drop_geo()
            return
        aneis = geodata.aneis_agua()
        linhas = geodata.linhas_paises() if self.show_borders else None
        if not aneis and not linhas:
            return
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        # simplificacao: a vista europeia tem dezenas de milhares de pontos e
        # o Tk paga cada um. Os vertices que em ecra ficam a menos de 1 px do
        # anterior nao se veem e saem do caminho.
        passo = 1.0
        chave = (round(self._ppd, 4), round(self._ox, 5), round(self._oy, 5), w, h)
        if chave == self._geo_key:
            return
        self._geo_key = chave
        # so se apagam os itens antigos: a terra firme e os marcos de cidade nao
        # sao desta camada e voltam a ser desenhados por _draw_land/_draw_base
        for item in self._geo_items:
            try:
                self.delete(item)
            except tk.TclError:
                pass
        # itens ja desenhados com a vista nova: nunca se apaga terra ou mar, que
        # dependem dos tiles e de _draw_land, ao recriar a agua e as fronteiras
        itens = self._geo_items
        for item in itens:
            try:
                self.delete(item)
            except tk.TclError:
                pass
        itens.clear()
        px0, py0, px1, py1 = -30.0, -30.0, w + 30.0, h + 30.0
        simplifica = self._simplifica
        agua = None
        if self.show_water:
            agua = self._pintar_agua(geodata.poligonos_agua(), w, h)
        if agua is not None:
            imagem, larg, alt = agua
            self._geo_img = imagem          # o Tk nao guarda a referencia
            itens.append(self.create_image(0, 0, image=imagem, anchor="nw",
                                           tags="geo"))
        if self.show_borders:
            meia = passo * 0.5
            pontos_borda = []
            for linha in linhas or ():
                xy = simplifica(linha, px0, py0, px1, py1, meia)
                if len(xy) >= 4 and _toca_vista(xy, px0, py0, px1, py1):
                    pontos_borda.extend(xy)
                    pontos_borda.append(xy[-2])      # linha de comprimento zero
                    pontos_borda.append(xy[-1])
        else:
            pontos_borda = []
        if pontos_borda:
            itens.append(self.create_line(*pontos_borda,
                                          fill=BORDER_COLOR, width=1, dash=BORDER_DASH,
                                          tags="geo"))
        try:
            self.tag_lower("geo")
        except tk.TclError:
            pass

    def _drop_geo(self):
        for item in self._geo_items:
            try:
                self.delete(item)
            except tk.TclError:
                pass
        self._geo_items = []
        self._geo_key = None
        self._geo_img = None

    def _base_span(self):
        """Area visivel em lon/lat, com margem para o paneo."""
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        lon0, lat1 = self._unproj(-60, -60)
        lon1, lat0 = self._unproj(w + 60, h + 60)
        return lon0, lon1, lat0, lat1

    def _clip_span(self, lon0, lon1, lat0, lat1):
        """Limita a vista (com margem) ao ambito que o servico de tiles cobre.

        Cobre o Canada e os Estados Unidos, por isso os graus contam sozinhos:
        era o tecto de 34..64 (a Europa) que cortava a base do mapa e fazia a
        camada das estradas crescer para fora do sítio certo do canvas.
        """
        if lon1 - lon0 > 46.0:
            mid = (lon0 + lon1) / 2.0
            lon0, lon1 = mid - 23.0, mid + 23.0
        if lat1 - lat0 > 28.0:
            mid = (lat0 + lat1) / 2.0
            lat0, lat1 = mid - 14.0, mid + 14.0
        return lon0, lon1, lat0, lat1

    def _mvt(self):
        return gamemap.vectortile

    def _tiles_for(self, lon0, lon1, lat0, lat1, z):
        return gamemap.tiles_for(lon0, lon1, lat0, lat1, z)

    def _zoom_for(self):
        """Nivel de zoom do servico de tiles para os pixels por grau visiveis."""
        z = max(3, min(TILE_ZOOM_MAX, int(round(self._terreno_zoom()))))
        # abaixo do zoom 6 os tiles so trazem cidades: procurar estradas neles
        # custava 60 ms por frame para devolver zero. A camada base salta para o
        # zoom onde ha estradas, cujos tiles (mais pequenos) decodificam rapido.
        return max(z, TILE_ZOOM_ROADS)

    def _terreno_zoom(self):
        """Zoom dos poligonos estaticos (agua e fronteiras), como o site.

        O estilo do site usa os tiles até ao zoom 9 (+-0,7 graus por tile) e o
        GeoJSON da agua e das fronteiras para o resto: e o que da o desenho da
        Europa com a costa e os lagos, sem dezenas de tiles.
        """
        z = int(round(math.log2(max(1.0, self._ppd) * 512.0 / 360.0)))
        return max(3, min(TILE_ZOOM_MAX, z))

    def _request_tiles(self, zoom=None):
        """Pede ao cache os tiles da vista actual (a decodificacao e dele)."""
        if not self.basemap:
            return
        zoom = zoom if zoom is not None else self._zoom_for()
        lon0, lon1, lat0, lat1 = self._base_span()
        if lon1 <= lon0 or lat1 <= lat0:
            return
        for z in (zoom, max(3, zoom - 1)):
            boxes = self._tiles_for(lon0, lon1, lat0, lat1, z)
            if len(boxes) > TILE_REQUEST_MAX:
                continue
            for x, y in boxes:
                self.basemap.request(z, x, y)
        # A vista seguinte continua a camada no zoom que ficou; pede-se o que
        # falta nos quatro cantos. Uma vista europeia tem tantos tiles de zoom 3
        # como de zoom 6: quando ambos ja chegaram, fica o desenho final.
        for z in (3, 4, 5, 6):
            boxes = self._tiles_for(lon0, lon1, lat0, lat1, z)
            if len(boxes) > TILE_REQUEST_MAX * 2:
                continue
            for x, y in boxes:
                self.basemap.request(z, x, y)

    def _ensure_basemap(self):
        """Pede os tiles do zoom actual; devolve True se apareceu coisa nova."""
        if not self.basemap or not self.show_roads:
            return False
        zoom = int(round(math.log2(max(1.0, self._ppd) * 512.0 / 360.0)))
        zoom = max(3, min(TILE_ZOOM_MAX, zoom))
        lon0, lon1, lat0, lat1 = self._base_span()
        if lon1 <= lon0 or lat1 <= lat0:
            return False
        before = self.basemap.fetched
        for z in (max(3, zoom - 1), zoom):
            tiles = self._tiles_for(lon0, lon1, lat0, lat1, z)
            if len(tiles) > TILE_REQUEST_MAX:   # zoom fino demais p/ a vista
                continue
            for x, y in tiles:
                self.basemap.request(z, x, y)
        if zoom != self._base_zoom or self.basemap.fetched != before:
            self._base_zoom = zoom
            return True
        return False

    def _draw_base(self):
        """Camada de estradas desenhada com poucos itens.

        O Tk repinta cada item do canvas por completo a cada update (~0,07 ms
        por item neste sistema), por isso uma camada com milhares de linhas
        estrangula o desenho. Em vez disso agrupam-se as vias por estilo e
        desaparecem as de menor importancia quando a vista fica densa: o
        resultado tem sempre poucas dezenas de itens e o mapa corre solto.
        A chave da vista e comparada antes de qualquer trabalho pesado.
        """
        if not self.basemap or not self.show_roads:
            if self._base_items:
                self._clear_base()
            return
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        lon0, lat1 = self._unproj(-60, -60)
        lon1, lat0 = self._unproj(w + 60, h + 60)
        z_use = self._zoom_for()
        # orcamento de leitura do disco: so a vista nova (mira o que ja esta em
        # cache por minuto de uso), nunca os frames seguintes
        mira = (round(self._ppd, 3), round(self._ox, 3), round(self._oy, 3), w, h)
        nova = self._base_mira != mira
        self._base_mira = mira
        # So se le do disco (o que trava) na vista nova OU enquanto a camada
        # estiver vazia a espera de materia. Fora disso copia-se a lista de
        # tiles ja em memoria (barato); antes cada pedido completado mandava
        # `update()` pelo fio do Tk e cada um desses ia ao disco ler dezenas
        # de tiles, o que a troca de aba sentia como dezenas de ms de pausa.
        ler_disco = nova or not self._base_items
        limite = time.time() + self.basemap._promover_ms / 1000.0 if ler_disco else None
        self.basemap._promover_limite = limite if limite is not None else 0.0
        m = 0.02
        lon0, lon1 = lon0 - m, lon1 + m
        lat0, lat1 = lat0 - m, lat1 + m
        tiles = {}
        for z in (z_use, max(3, z_use - 1)):
            boxes = gamemap.tiles_for(lon0, lon1, lat0, lat1, z)
            if len(boxes) > TILE_REQUEST_MAX:
                continue
            encontrados = 0
            for x, y in boxes:
                if limite is not None and time.time() >= limite:
                    break                         # orcamento esgotado: o resto vem depois
                data = self.basemap.peek(z, x, y, disco=ler_disco)   # sem decodificar aqui
                if data:
                    tiles[(z, x, y)] = data
                    encontrados += 1
            # Um tile vazio (mar aberto, onde o servico pinta um traco de
            # cobertura) e um sinal valido: se bastar um para a vista, desenha.
            # Coerencia do desenho: um tile tem ~0,4 graus de largura e a vista
            # caber em seis e o que mantem os tracos juntos. Se nao chegou
            # nenhum, o nivel fica para depois; se chegou pelo menos um de cada
            # tres, desenha-se con os que ha (os cantos chegam entretanto).
            # Antes bastava um tile para se aceitar o nivel inteiro, e os seis
            # tiles esparsos do zoom 6 faziam as cunhas cinzentas do mapa.
            if boxes and encontrados >= max(1, len(boxes) // 3):
                break

        if not tiles:
            # tiles ainda a caminho: pede-os e deixa o _poll_basemap voltar aqui.
            # Um after(60) aqui podia ficar sempre a vencer (cada desenho demora
            # mais que o intervalo) e o update() nunca devolvia o controlo.
            self._base_pendente = True
            self._request_tiles(z_use)
            return
        # ainda ha tiles do zoom fino por chegar? volta depressa
        self._base_pendente = True
        # A chave so depende da vista (escala, centro, tamanho e nivel): os tiles
        # que existem chegam depois e o _poll_basemap repete o desenho, mas se a
        # lista de tiles entrasse na chave cada chegada de tiles do zoom largo
        # refazia a camada das estradas (centenas de ms) sem mudar um pixel.
        key = (round(self._ppd, 3), round(lon0, 4), round(lat0, 4),
               round(lon1, 4), round(lat1, 4), w, h, z_use)
        if key == self._base_key and (self._base_items or not self._base_pendente or self.basemap.pending()):
            return
        ferries, cities = [], []
        for geoms in tiles.values():
            _r, f, c = gamemap.collect((geoms,))
            ferries.extend(f)
            cities.extend(c)
        proj = self._proj
        px0, py0, px1, py1 = -40.0, -40.0, w + 40.0, h + 40.0
        # por classe: lista de (importancia, pontos) dos trocos visiveis. A
        # importancia de uma via e a sua extensao em km de jogo: numa vista a
        # escala da Europa as autoestradas valem metros de ecra e as ruas de
        # servico centimetros, por isso a ordem mantem-se certa em qualquer zoom.
        buckets = {}
        total = 0
        # Os tiles de cada zoom tem o mesmo sistema de coordenadas: em vez de
        # projectar cada via, metade dos pontos de uma via ja se sabe onde cai
        # estava a medir zonas do tile em vez da via.
        zonas = {}
        for zoom in tiles:
            xx0, yy0 = proj(*_tile_origin(zoom[0], zoom[1], zoom[2]))
            xx1, yy1 = proj(*_tile_origin(zoom[0], zoom[1] + 1, zoom[2] + 1))
            zonas[zoom] = (min(xx0, xx1), min(yy0, yy1), max(xx0, xx1), max(yy0, yy1))
        for zoom, geoms in tiles.items():
            zx0, zy0, zx1, zy1 = zonas[zoom]
            if zx1 < px0 or zx0 > px1 or zy1 < py0 or zy0 > py1:
                continue                    # tile fora da vista: nem se projeta
            min_len = ROAD_MIN_LEN.get(zoom[0], 0.0)
            for cls, rings in gamemap.collect((geoms,))[0]:
                if cls not in ROAD_COLORS:
                    continue
                for ring in rings:
                    if len(ring) < 2:
                        continue
                    size = _ring_size(ring)
                    if min_len and size < min_len:
                        continue
                    # comprimento real da via (graus de jogo), nao o do tile
                    km = _ring_len(ring) * 111.0
                    xy = [v for lon, lat in ring for v in proj(lon, lat)]
                    if len(xy) < 4:
                        continue
                    xs = xy[0::2]
                    ys = xy[1::2]
                    if max(xs) < px0 or min(xs) > px1 or max(ys) < py0 or min(ys) > py1:
                        continue                    # fora do ecra: nem se corta
                    # Uma via nunca atravessa mais de meia Europa: os aneis
                    # enormes sao a cobertura maritima do servico, que pintada
                    # com cor de estrada dava as cunhas cinzentas do mapa.
                    largura = max(xs) - min(xs)
                    altura = max(ys) - min(ys)
                    if largura > w * 1.5 or altura > h * 1.5:
                        continue
                    # Ha aneis com 50 pontos mas com 100 km de ponta a ponta: o
                    # servico junta num so anel vias que nao tem nada a ver (so
                    # com a escala de pais). Desenhados, davam as diagonais
                    # compridas que atravesavam o mapa. Cada segmento mais
                    # longo do que a vista (75 km) e um salto e parte o anel.
                    passo = max(45.0, w * 0.065)      # px; 30 a 70 km conforme o zoom
                    for troco in _quebra_saltos(xy, passo):
                        if len(troco) < 4:
                            continue
                        # o comprimento mede-se no troco inteiro: o corte na
                        # vista pode ficar com dois pontos e mesma importancia
                        memo = _ring_len_segmentos(troco)
                        for cut in _clip_line(troco, px0, py0, px1, py1):
                            buckets.setdefault(cls, []).append((memo, cut))
                            total += 1
        # so agora a vista conta como desenhada: a meio desta funcao a camada
        # anterior ja foi apagada e uma chegada pelo fio do Tk (update() dentro
        # de _request_tiles) apanhava itens a zero e gravava a chave nova
        self._base_key = key
        self._drop_base()
        items = self._base_items
        self._paint_bg()
        # orcamento: mantem primeiro as vias de maior importancia e por classe a
        # que se quer dar prioridade. Conta-se em pontos (o custo real de
        # repintura do Tk) e nao em vias: as vias principais tem centenas de
        # pontos e tomavam o orcamento todo so com poucas dezenas de trocos.
        # A prioridade e a distancia real em km (nao o zoom de onde veio o
        # tile): a escala de pais traz as autoestradas longas, os tiles finos
        # trazem as ruas locais curtas. Antes a ordem era por classe e todas as
        # locais vinham depois de todas as autoestradas, e a escala de pais
        # ficava fora da linha que se ve.
        order = ("freeway", "divided", "local")
        kept = {cls: [] for cls in order}
        left = BASE_POINT_BUDGET
        todo = []
        for cls in order:
            todo += [(cls, cut, km) for km, cut in (buckets.get(cls) or [])]
        todo.sort(key=lambda g: g[2], reverse=True)
        for cls, cut, _km in todo:
            pts = len(cut) // 2
            if pts > left:
                # corta o que couber no que falta do orcamento (as vias
                # principais passam a ter prioridade sobre as ruas de servico)
                pts = left
                if pts < 3:
                    continue
                cut = cut[:pts * 2]
            kept[cls].append(cut)
            left -= pts
            if left <= 0:
                break
        dropped = sum(len(v) for v in buckets.values()) - sum(len(v) for v in kept.values())
        self._base_dropped = dropped
        # um item por classe: o Tk liga os pontos de um mesmo item, por isso cada
        # troco termina com um ponto repetido em cima do proprio inicio (linha de
        # comprimento zero desenha nada) e so depois vem o troco seguinte, sem
        # tracos diagonais falsos. Milhares de itens custavam segundos ao Tk.
        for cls in ("freeway", "divided"):
            flat = _flat_paths(kept.get(cls, ()))
            if flat:
                items.append(self.create_line(*flat, fill=ROAD_CASE, width=ROAD_WIDTH[cls] + 2.4,
                                              capstyle="round", joinstyle="round", tags="base"))
        for cls in order:
            flat = _flat_paths(kept.get(cls, ()))
            if flat:
                items.append(self.create_line(*flat, fill=ROAD_COLORS[cls],
                                              width=ROAD_WIDTH.get(cls, 1.35),
                                              capstyle="round", joinstyle="round", tags="base"))
        ferry_polys = []
        for _cls, rings in ferries[:20]:
            for ring in rings:
                xy = [v for lon, lat in ring for v in proj(lon, lat)]
                ferry_polys.extend(_clip_line(xy, px0, py0, px1, py1))
                if len(ferry_polys) >= 6:
                    break
            if len(ferry_polys) >= 6:
                break
        # travessias de barco: um item por troco, com os pontos repetidos entre
        # trocos. Num item unico, o Tk ligava o fim de uma travessia ao inicio da
        # seguinte e desenhava diagonais longas pela Europa.
        for cut in ferry_polys:
            items.append(self.create_line(*cut, fill=FERRY_COLOR, width=1.3, dash=(3, 4),
                                          capstyle="round", tags="base"))
        if cities:
            self._base_cities = cities
        self.tag_lower("base")
        self._base_count = total

    def _clear_base(self):
        for item in self._base_items:
            try:
                self.delete(item)
            except tk.TclError:
                pass
        self._base_items = []
        self._base_key = None
        self._paint_bg()

    def _drop_base(self):
        """Apaga o desenho do fundo (sem tocar na chave da vista)."""
        for item in self._base_items:
            try:
                self.delete(item)
            except tk.TclError:
                pass
        self._base_items = []
        self._base_count = 0

    def _paint_bg(self):
        """Fundo do mapa (verde-cinza do HaulMP) num item unico, sempre em baixo."""
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        if self._bg_item is not None:
            try:
                self.coords(self._bg_item, -2, -2, w + 2, h + 2)
                return
            except tk.TclError:
                self._bg_item = None
        try:
            self._bg_item = self.create_rectangle(-2, -2, w + 2, h + 2, fill=MAP_BG,
                                                  outline="", tags="basemap_bg")
            self.tag_lower("basemap_bg")
        except tk.TclError:
            self._bg_item = None

    def base_cities(self):
        """Cidades vindas dos tiles (nome, lon, lat, escala)."""
        return self._base_cities

    def set_live(self, players, events=(), own=()):
        """Recebe o estado do HaulMP; o desenho faz-se no proximo frame.

        Redesenhar aqui obrigava o Tk a um update completo por cada chegada de
        dados. Marcar _live_dirty deixa o custo no _tick (max. um por frame).
        """
        self.players = list(players or [])
        self.events = list(events or [])
        self.own = {n.lower() for n in own if n}
        self._live_dirty = True

    def set_marker(self, lon, lat):
        self.marker = (lon, lat)
        self._live_dirty = True

    def _raise_layers(self):
        """Mantem veiculos/cidades por cima das estradas vindas dos tiles.

        Os itens da base são criados a cada reforco de tiles; sem isto cada
        actualizacao do mapa ficava por baixo das estradas.
        """
        try:
            self.tag_raise("live")
            self.tag_raise("own")
            self.tag_raise("city")
            self.tag_raise("route")
            self.tag_raise("hover")
        except tk.TclError:
            pass

    def sync_live(self):
        """Desenha a camada de veiculos se houver dados novos (chamado no _tick).

        Aqui só se mexe no pino do jogador (duas formas); apagar e redesenhar
        as 238 cidades a cada segundo custava mais do que o proprio mapa.
        """
        if not self._live_dirty:
            return
        self._live_dirty = False
        self._draw_live()
        self._raise_layers()
        w, h = max(1, self.winfo_width()), max(1, self.winfo_height())
        key = self._cities_key_now()
        if not self._cities_drawn or key != self._cities_key:
            self.delete("city")
            self._draw_cities(w, h)
            self._cities_drawn = True
            self._cities_key = key
        else:
            self._sync_own_city(key)

    def _cities_key_now(self):
        """Estado de que depende o desenho das cidades (centro, zoom, etc.)."""
        return (round(self._ppd, 3), round(self._ox, 4), round(self._oy, 4),
                self.selected, self.current, tuple(self.highlight),
                len(self._filtered))

    def _own_city_id(self):
        """Cidade onde o jogador esta (pino verde destacado), se conhecida."""
        if not self.marker:
            return None
        lon, lat = self.marker
        best, bestd = None, None
        for cty in self.cities:
            dx = cty["lon"] - lon
            if dx > 4 or dx < -4:
                continue
            d = dx * dx + (cty["lat"] - lat) ** 2
            if bestd is None or d < bestd:
                best, bestd = cty["id"], d
        if bestd is None or bestd > 0.25:
            return None
        return best

    def _sync_own_city(self, key):
        """Refaz apenas o pino da cidade onde o jogador esta."""
        own = self._own_city_id()
        if own == getattr(self, "_own_city_shown", None):
            return
        self._own_city_shown = own
        if not own:
            return
        w, h = max(1, self.winfo_width()), max(1, self.winfo_height())
        self.delete("city_own")
        self.current = own
        self._draw_cities(w, h, only={own})

    def focus_player(self, player):
        self.center_on(player["lon"], player["lat"], max(self._ppd, 26.0))

    # ---------------------------------------------------------------- eventos
    def _press(self, e):
        self._drag = (e.x, e.y, self._ox, self._oy)
        self._moved = False

    def _drag_motion(self, e):
        if not self._drag:
            return
        x0, y0, ox0, oy0 = self._drag
        if abs(e.x - x0) + abs(e.y - y0) > 5:
            self._moved = True
            self.configure(cursor="fleur")
        self._ox = ox0 - (e.x - x0) / self._ppd
        self._oy = oy0 + (e.y - y0) / self._ppd
        self._draw()

    def _release(self, e):
        self._drag = None
        if self._moved:
            self._notify()
            return
        city = self._city_at(e.x, e.y)
        if city:
            if self.on_city:
                self.on_city(city)
            return
        if self.on_blank:
            self.on_blank(*self._unproj(e.x, e.y))

    def _wheel(self, e):
        self.zoom_by(1.22 if e.delta > 0 else 1 / 1.22, e.x, e.y)

    def _hover(self, e):
        # o rato pode sair por cima de um widget flutuante (a legenda do mapa):
        # sem o tooltip a desaparecer aqui, o nome do jogador ficava colado.
        if not (0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height()):
            self._clear_hover()
            return
        self._hover_em = time.time()
        city = self._city_at(e.x, e.y)
        player = None if city else self._player_at(e.x, e.y)
        if city is not self._hover_city or player is not self._hover_player:
            self._hover_city = city
            self._hover_player = player
            self.configure(cursor="hand2" if (city or player) else "fleur")
            # so a camada do balao: um _draw() completo aqui reconstruia centenas
            # de cidades e veiculos a cada pixel de rato e fazia o mapa arrastar-se.
            try:
                self.delete("hover")
                self._draw_hover(max(1, self.winfo_width()), max(1, self.winfo_height()))
            except tk.TclError:
                pass
        else:
            # o veiculo do balao mexe-se: com o rato parado no mesmo ponto, o
            # jogador que estava por baixo sai e outro entra, e o balao tem de
            # seguir o rato (ou sair, se ja nao houver ninguem ali). Antes ficava
            # pendurado no jogador antigo ate o rato se mexer.
            self._safe(lambda: self.delete("hover"))
            self._safe(lambda: self._draw_hover(max(1, self.winfo_width()),
                                                max(1, self.winfo_height())))

    def bhover_armar(self):
        """Liga a verificação periódica do rato (ver _hover_vigia)."""
        self.bhover_cancel()
        self.bhover = self.after(500, self._hover_vigia)

    def bhover_cancel(self):
        if self.bhover is not None:
            try:
                self.after_cancel(self.bhover)
            except Exception:
                pass
            self.bhover = None

    def _hover_vigia(self):
        self.bhover = None
        if not self.winfo_exists():
            return
        dentro = True
        try:
            px, py = self.winfo_pointerxy()
            rx, ry = self.winfo_rootx(), self.winfo_rooty()
            dentro = (rx <= px < rx + self.winfo_width() and
                      ry <= py < ry + self.winfo_height())
        except tk.TclError:
            dentro = False
        if dentro:
            # Com o rato sobre o mapa o balao e do _hover. So se mantem a
            # verificacao viva enquanto houver balao para acompanhar; se o
            # rato esta dentro mas o balao ja nao se mexe ha mais de 1,5 s, o
            # <Leave> perdeu-se (o rato saiu por cima da legenda) e o balao sai.
            if self._hover_city or self._hover_player:
                if time.time() - self._hover_em > 1.5:
                    self._hover_city = None
                    self._hover_player = None
                    self._safe(lambda: self.delete("hover"))
                    self._safe(lambda: self.configure(cursor="fleur"))
                else:
                    self.bhover = self.after(500, self._hover_vigia)
        else:
            # o rato saiu: sai o balao e o que estiver marcado, mesmo que o
            # <Leave> se tenha perdido (o nome do jogador ficava colado)
            self._hover_city = None
            self._hover_player = None
            self._hover_em = 0.0
            self._safe(lambda: self.delete("hover"))
            self._safe(lambda: self.configure(cursor="fleur"))
            self.bhover = self.after(500, self._hover_vigia)

    def _clear_hover(self):
        """Some com o tooltip sempre, mesmo que o estado diga que nada mudou.

        (Antes só limpava quando havia cidade/jogador marcado: se o evento de
        sair se perdia, o nome do jogador ficava "colado" no mapa.)
        """
        self._hover_city = None
        self._hover_player = None
        self._hover_em = 0.0
        # rede de seguranca a mais do <Leave>: a cada meio segundo, se o rato ja
        # nao esta sobre o mapa (foi para a legenda, para um botao ou para fora
        # da janela), o balao sai. Uma <Leave> que o Tk engolisse durante uma
        # repintura deixava o nome do jogador pendurado no mapa.
        self.bhover_cancel()
        self.bhover_armar()
        self._safe(lambda: self.delete("hover"))
        self._safe(lambda: self.configure(cursor="fleur"))

    def _safe(self, fn):
        try:
            fn()
        except tk.TclError:
            pass

    def _city_at(self, x, y):
        best, bestd = None, 18.0
        for c in self._filtered:
            cx, cy = self._proj(c["lon"], c["lat"])
            d = math.hypot(cx - x, cy - y)
            if d < bestd:
                best, bestd = c, d
        return best

    def _player_at(self, x, y):
        best, bestd = None, 9.0
        for p in self.players:
            px, py = self._proj(p["lon"], p["lat"])
            d = math.hypot(px - x, py - y)
            if d < bestd:
                best, bestd = p, d
        return best

    # ------------------------------------------------------------------ desenho
    def _draw(self):
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        if w < 40 or h < 40:
            return
        # A camada de estradas tem itens proprios e sobrevive entre frames; so se
        # reconstroi em _draw_base quando a vista muda de facto.
        self._cities_drawn = False
        self.delete("grid")
        self.delete("city")
        self.delete("route")
        self.delete("hover")
        if self.show_roads and self.basemap:
            self._ensure_basemap()
            self._draw_base()
        else:
            self._draw_grid(w, h)
        self._draw_route(w, h)
        self._draw_base_markers(w, h)
        self._draw_live()
        self._draw_cities(w, h)
        self._cities_drawn = True
        self._cities_key = self._cities_key_now()
        self._draw_hover(w, h)
        self._raise_layers()

    def _draw_base_markers(self, w, h):
        """Pontos de cidade vindos dos tiles, discretos, só a meio/baixo zoom."""
        if not self.show_roads or not self._base_roads_ready():
            return
        sel = self.selected
        for name, lon, lat, rank in self._base_cities:
            if rank > 6 and self._ppd < 10:
                continue
            x, y = self._proj(lon, lat)
            if x < -20 or x > w + 20 or y < -20 or y > h + 20:
                continue
            r = 1.9 if rank <= 2 else 1.4 if rank <= 5 else 1.0
            col = T.mix(self._bg, "#8fa2b0", 0.85 if rank <= 2 else 0.55)
            self.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="", tags="city")

    def _base_roads_ready(self):
        return bool(self._base_items)

    def _draw_grid(self, w, h):
        step = 20 if self._ppd < 4 else 10 if self._ppd < 8 else 5 if self._ppd < 18 else 2 if self._ppd < 45 else 1
        line = T.mix(self._bg, "#ffffff", 0.05)
        lon0, lat1 = self._unproj(0, 0)
        lon1, lat0 = self._unproj(w, h)
        g = math.floor(lon0 / step) * step
        while g <= lon1:
            x = self._proj(g, 0)[0]
            self.create_line(x, 0, x, h, fill=line, tags="grid")
            g += step
        g = math.floor(lat0 / step) * step
        while g <= lat1:
            y = self._proj(0, g)[1]
            self.create_line(0, y, w, y, fill=line, tags="grid")
            g += step

    def _route_points(self):
        r = self.route
        if isinstance(r, dict):
            r = r.get("stops")
        return [(p["lon"], p["lat"]) for p in (r or [])]

    def _draw_route(self, w, h):
        pts = self._route_points()
        if len(pts) < 2:
            return
        xy = [self._proj(lon, lat) for lon, lat in pts]
        # A linha suavizada do Tk foge muito para fora dos pontos que lhe dao:
        # a rota passa por cima de Milao/Odesa sem la ir. Uma dobra arredondada
        # segue a rota que se escolheu.
        flat = [v for p in xy for v in p]
        self.create_line(*flat, fill=T.mix(self._bg, T.GREEN, 0.30), width=9,
                         capstyle="round", joinstyle="round", tags="route")
        self.create_line(*flat, fill=T.GREEN, width=2.6,
                         capstyle="round", joinstyle="round", tags="route")
        # marcadores de inicio/fim (2 itens)
        for (x, y), col in ((xy[0], T.GREEN), (xy[-1], T.ORANGE)):
            self.create_oval(x - 6, y - 6, x + 6, y + 6, fill=self._bg, outline=col,
                             width=2.2, tags="route")
            self.create_oval(x - 2.4, y - 2.4, x + 2.4, y + 2.4, fill=col, outline="",
                             tags="route")

    def _draw_live(self):
        """Veiculos e eventos do HaulMP.

        Com centenas de jogadores, um item por veiculo custa dezenas de ms a
        cada actualizacao. Acima de 110 veiculos visiveis a camada passa a
        agregar por celula de ecrã (bolhas com o numero), o que mantem o custo
        baixo sem esconder ninguem; ao aproximar, os veiculos individuais
        voltam a aparecer.
        """
        if not self.show_live:
            self.delete("live")
            self.delete("own")
            self._live_sig = None
            return
        sig = self._live_signature()
        if sig is not None and sig == self._live_sig:
            return              # nada mudou (jogadores parados): mantem o desenho
        self._live_sig = sig
        self.delete("live")
        self.delete("own")
        w = self.winfo_width()
        h = self.winfo_height()
        bg = self._bg
        proj = self._proj
        # bloco atomico: centenas de itens de uma vez num so envio ao Tk
        self._draw_live_items(w, h, bg, proj)

    def _draw_live_items(self, w, h, bg, proj):
        """Corpo do _draw_live (dentro de _Atomic)."""
        # --- eventos do servidor: um unico item por tipo de ocorrencia
        if self.show_events and self.events:
            by_kind = {}
            for ev in self.events:
                x, y = proj(ev["lon"], ev["lat"])
                if -20 < x < w + 20 and -20 < y < h + 20:
                    by_kind.setdefault(ev.get("kind"), []).append((x, y))
            for kind, pts in by_kind.items():
                col = T.mix(bg, _kind_color(kind), 0.62)
                shapes = [(x, y - 4, x + 4.4, y, x, y + 4, x - 4.4, y) for x, y in pts]
                self._polys(shapes, fill=col, outline="", tags="live", atomic=True)
        # --- veiculos
        if self.marker:
            try:
                lon, lat = self.marker
                mx, my = proj(lon, lat)
                if -30 < mx < w + 30 and -30 < my < h + 30:
                    self._ring(mx, my, 7.5, T.mix(bg, T.AMBER, 0.85), "own")
                    self._dot(mx, my, 3.4, T.AMBER, "own")
            except (TypeError, ValueError):
                pass
        if not self.players:
            return
        visible = []
        for p in self.players:
            try:
                x, y = proj(p["lon"], p["lat"])
            except (KeyError, TypeError, ValueError):
                continue
            if -20 < x < w + 20 and -20 < y < h + 20:
                visible.append((p, x, y))
        if len(visible) > 110:
            self._draw_live_clusters(visible, w, h)
            return
        groups = {}
        for p, x, y in visible:
            mine = bool(self.own) and str(p.get("name", "")).lower() in self.own
            if p.get("ghost"):
                key = "ghost"
            elif mine:
                key = "mine"
            elif float(p.get("speed") or 0) > 2:
                key = "move"
            else:
                key = "stop"
            groups.setdefault(key, []).append((p, x, y))
        style = {
            "ghost": (T.mix(bg, T.MUTED, 0.55), 3.2),
            "stop": (T.mix(bg, T.CYAN, 0.55), 4.2),
            "move": (T.CYAN, 4.2),
            "mine": (T.AMBER2, 5.4),
        }
        for key in ("ghost", "stop", "move", "mine"):
            group = groups.get(key)
            if not group:
                continue
            col, size = style[key]
            for p, x, y in group:
                half_w = size * (0.72 if p.get("coach") else 0.62)
                half_l = size * (1.25 if p.get("coach") else 1.0)
                poly = self._vehicle_poly(x, y, half_w, half_l, p.get("heading"))
                # Cada veiculo fica no seu item: um unico polygon ligaria todos
                # os simbolos numa forma fechada.
                self.create_polygon(*poly, fill=col, outline=bg, width=1.0, tags="live")
                if key == "mine":
                    # o proprio autocarro: um contorno a volta para nunca se perder
                    self._ring(x, y, size * 2.0, T.AMBER, "own")

    def _draw_live_clusters(self, visible, w, h, so_mim=False):
        """Agrega veiculos visiveis em bolhas, para vistas continentais."""
        # Poucas bolhas, grandes: cada bolha e um item, e centenas de itens
        # faziam o Tk levar mais de segundo a repintar a janela toda (a troca
        # de aba sentia-se como uma pausa). Com ~45 px por celula ficam umas
        # 70 a 90 bolhas, com cada regiao legivel.
        cell = max(45.0, math.sqrt(max(1.0, w * h) / 42.0))
        groups = {}
        for p, x, y in visible:
            groups.setdefault((int(x // cell), int(y // cell)), []).append((p, x, y))
        itens = {}
        for (gx, gy), group in groups.items():
            n = len(group)
            x = sum(g[1] for g in group) / n
            y = sum(g[2] for g in group) / n
            mine = bool(self.own) and any(
                str(g[0].get("name", "")).lower() in self.own for g in group)
            moving = sum(1 for g in group if float(g[0].get("speed") or 0) > 2)
            col = T.AMBER2 if mine else (T.CYAN if moving * 2 >= n else
                                         T.mix(self._bg, T.CYAN, 0.62))
            r = min(11.0, 3.2 + math.log2(n + 1) * 2.0)
            # Um item por grupo: com ~100 grupos, 300 itens (bolhas, numeros e
            # contornos) faziam o Tk levar mais de segundo a repintar a janela
            # toda, e a troca de aba sentia-se como uma pausa. Os itens vao por
            # agrupamento de cor e de tamanho num so polygon; cada sub-forma
            # fica debaixo da chave certa para o _polys nunca esperar resposta.
            itens.setdefault(col, {}).setdefault(round(r, 1), []).append(
                (x, y, n, mine))
        for col, por_raio in itens.items():
            for raio, grupo in por_raio.items():
                numeros = []
                for x, y, n, mine in grupo:
                    r = raio
                    # Um item por bolha: juntar os discos todos num poligono so
                    # fazia o Tk ligar a ultima bolha a seguinte e encher a
                    # Europa de cunhas azuis entre os grupos.
                    self.create_polygon(*_disco(x, y, r), fill=col,
                                        outline=self._bg, width=1.0, tags="live")
                    if n > 1 and r >= 6.5 and cell >= 34:
                        numeros.append((x, y, str(n)))
                    if mine:
                        self._ring(x, y, r + 4.0, T.AMBER, "own")
                for x, y, txt in numeros:
                    self.create_text(x, y, text=txt, fill=self._bg,
                                     font=T.font(6.5, "bold"), tags="live")

    def _live_signature(self):
        """Resumo do que se ve: se não mudar, o Tk não precisa de repintar nada."""
        w, h = self.winfo_width(), self.winfo_height()
        try:
            step = max(1, int(round(self._ppd / 6.0)))   # ~1 px por unidade
            sig = (w, h, step, round(self.pulse, 1), bool(self.show_events))
            sig += tuple((p.get("ghost"), p.get("coach"), int(p["speed"] > 2),
                          int(p["lon"] * 60 * step), int(p["lat"] * 60 * step),
                          None if p.get("heading") is None else int(p["heading"] * 4))
                         for p in self.players)
            sig += tuple((e.get("kind"), int(e["lon"] * 60), int(e["lat"] * 60))
                         for e in self.events) if self.show_events else ()
            return sig
        except (TypeError, ValueError):
            return None

    def _vehicle_poly(self, x, y, half_w, half_l, heading):
        """Caminho do simbolo do veiculo no ecrã (frente = sentido do movimento)."""
        if heading is None:
            return (x - half_w, y - half_l, x + half_w, y - half_l,
                    x + half_w, y + half_l, x - half_w, y + half_l)
        hx, hy = -math.sin(heading), -math.cos(heading)
        px, py = -hy, hx

        def pt(fwd, side):
            return (x + hx * fwd + px * side, y + hy * fwd + py * side)

        return pt(half_l, 0) + pt(-half_l * 0.72, half_w) + pt(-half_l, half_w * 0.55) + \
            pt(-half_l, -half_w * 0.55) + pt(-half_l * 0.72, -half_w)

    def _dot(self, x, y, r, col, tag):
        self.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="", tags=tag)

    def _ring(self, x, y, r, col, tag):
        self.create_oval(x - r, y - r, x + r, y + r, outline=col, width=1.5, tags=tag)

    def _polys(self, shapes, atomic=False, **kw):
        """Desenha varios simbolos; devolve os itens criados.

        Os simbolos minuciosos (veiculos) não podem ir num unico item: o Tk
        fecha o contorno de cada sub-caminho com uma linha do ultimo vertice ao
        primeiro, o que ligava a cauda dum veiculo ao veiculo seguinte. Esses
        vão um a um; só os poligonos convexos (setas dos eventos) são unidos num
        unico item, que e o que mantem centenas de marcadores a correr soltos.
        """
        if not shapes:
            return []
        if atomic or len(shapes) > POLY_BATCH:
            made = []
            for sh in shapes:
                made.append(self.create_polygon(*sh, **kw))
            return made
        flat = []
        for sh in shapes:
            if flat:
                flat.extend((flat[-2], flat[-1]))   # ponto repetido = quebra
            flat.extend(sh)
        return [self.create_polygon(*flat, **kw)]

    def _draw_cities(self, w, h, only=None):
        """Cidades e etiquetas; only limita o desenho (o sync_live só refaz o pino)."""
        order = {cid: i + 1 for i, cid in enumerate(self.highlight)}
        placed = {}
        font_big = T.font(8, "bold")
        widths = self._label_widths()
        for cty in self._filtered:
            if only is not None and cty["id"] not in only:
                continue
            x, y = self._proj(cty["lon"], cty["lat"])
            if x < -40 or x > w + 40 or y < -40 or y > h + 40:
                continue
            if cty["id"] in order:
                self.create_oval(x - 9, y - 9, x + 9, y + 9, fill=T.AMBER,
                                 outline=T.mix(self._bg, T.AMBER2, 0.9), width=1.4, tags="city")
                self.create_text(x, y + 0.5, text=str(order[cty["id"]]), fill="#141a22",
                                 font=T.font(8, "bold"), tags="city")
                continue
            tier = cty["tier"]
            r = 2.6 if tier == 3 else 2.0 if tier == 2 else 1.5
            sel = cty["id"] == self.selected
            if sel:
                self.create_oval(x - 9, y - 9, x + 9, y + 9, outline=T.AMBER, width=1.6, tags="city")
            color = T.AMBER if sel else (T.GREEN if cty["id"] == self.current else
                                         T.mix(self._bg, T.MUTED, 0.8))
            self.create_oval(x - r, y - r, x + r, y + r, fill=color, outline="",
                             tags=("city", "city_own") if cty["id"] == self.current else "city")
            if tier < 2 and self._ppd < 14:
                continue
            if tier < 3 and self._ppd < 5:
                continue
            tw = widths.get(cty["id"]) or T.measure(font_big, cty["name"])
            # caixa com a altura real da linha (-20..-6 era so 1 px: as etiquetas
            # encavalitavam-se todas por cima do mesmo ponto)
            box = (x - tw / 2 - 3, y - 21, x + tw / 2 + 3, y - 3)
            # so poe a etiqueta onde ha espaco (as 238 cidades nunca se sobrepoem)
            if any(o[2] >= box[0] and o[0] <= box[2] and o[3] >= box[1] and o[1] <= box[3]
                   for o in placed.values()):
                continue
            placed[cty["id"]] = box
            self.create_text(x, y - 13, text=cty["name"],
                             fill=T.mix(self._bg, T.TXT if tier == 3 else T.MUTED, 0.95),
                             font=font_big, tags="city")

    def _label_widths(self):
        """Larguras de texto medidas uma vez (T.measure custa caro por frame)."""
        cache = self._widths
        for cty in self._filtered:
            if cty["id"] not in cache:
                cache[cty["id"]] = T.measure(T.font(8, "bold"), cty["name"])
        return cache

    def _draw_hover(self, w, h):
        cty, ply = self._hover_city, self._hover_player
        if not (cty or ply):
            return
        if cty:
            x, y = self._proj(cty["lon"], cty["lat"])
            text = f'{cty["name"]} - {cty["country"]}'
        else:
            x, y = self._proj(ply["lon"], ply["lat"])
            text = f'{ply["name"]} - {ply["speed"]:.0f} km/h'
        tw = T.measure(T.font(9, "bold"), text) + 22
        bx = min(max(8, x - tw / 2), max(8, w - tw - 8))
        by = y - 44 if y > 62 else y + 16
        # a etiqueta leva o marcador "hover": sem ela, _guardar_hover nao a
        # encontrava, e o balao de um nome antigo ficava no mapa para sempre
        T.round_rect(self, bx, by, bx + tw, by + 26, 8, fill=T.RAISE, outline=T.LINE2,
                     tags="hover")
        self.create_text(bx + tw / 2, by + 13, text=text, fill=T.TXT, font=T.font(9, "bold"),
                         tags="hover")

    # ------------------------------------------------------------------ anim
    def start_pulse(self, ms=650):
        if self._anim is None:
            self._anim = self.after(ms, self._tick_pulse)

    def stop_pulse(self):
        self._stopped = True
        if self._anim is not None:
            try:
                self.after_cancel(self._anim)
            except Exception:
                pass
            self._anim = None

    def _tick_pulse(self):
        self._anim = None
        # o app fecha antes do proximo tick: reagendar aqui era um erro de Tcl
        if self._stopped or not self.winfo_exists():
            return
        if self.own:
            self.pulse = (self.pulse + 0.06) % 1.0
            self._live_dirty = True
        self.sync_live()
        self._anim = self.after(650, self._tick_pulse)
