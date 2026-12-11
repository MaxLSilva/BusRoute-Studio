"""Dados geograficos estaticos do mapa do HaulMP (agua, paises, paragens).

O estilo oficial (live-map.04426b3aabd9.js) desenha o mapa com tres fontes:
os tiles do jogo (estradas, areas e cidades), "water.geojson" (lagos, rios e
mar, em MultiPolygon) e "countries.geojson" (fronteiras, em MultiLineString).
O fundo #272c2e e o continente: os tiles do jogo não trazem poligonos de terra.

Os ficheiros são descarregados uma vez para %LOCALAPPDATA%\BusRouteETS2\geo e
ficam em cache. Qualquer falha devolve None: o mapa desenha-se sem essa camada,
nunca com uma excepcao.
"""
from __future__ import annotations

import bisect
import json
import os
import threading
import urllib.request

BASE = "https://map.haulmp.com"
_CABECALHOS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept": "*/*",
    "Referer": BASE + "/",
}
# maiores primeiro: e a versao que o site pede (v=1622-iceland)
FICHEIROS = {
    "water": ("water.geojson", "/water.geojson?v=1622-iceland", 8192),
    "countries": ("countries.geojson", "/countries.geojson", 8192),
    "bus": ("bus-stations.geojson", "/bus-stations.geojson?v=1622-coaches", 8192),
}

_lock = threading.Lock()
_dados = {}


def _dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "BusRouteETS2", "geo")


def _caminho(chave: str) -> str:
    return os.path.join(_dir(), FICHEIROS[chave][0])


def _descarregar(chave: str) -> bytes:
    _nome, rota, _min = FICHEIROS[chave]
    pedido = urllib.request.Request(BASE + rota, headers=_CABECALHOS)
    with urllib.request.urlopen(pedido, timeout=25) as resp:
        dados = resp.read()
    if len(dados) < 64:
        raise ValueError("resposta vazia")
    destino = _caminho(chave)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    temporario = destino + ".part"
    with open(temporario, "wb") as fh:
        fh.write(dados)
    os.replace(temporario, destino)
    return dados


def _ler(chave: str):
    dados = None
    try:
        with open(_caminho(chave), "rb") as fh:
            dados = fh.read()
    except OSError:
        dados = None
    if dados is None or len(dados) < 64:
        dados = _descarregar(chave)
    return json.loads(dados.decode("utf-8"))


def obter(chave: str):
    """Dados já em memoria, ou None (sem ir a rede)."""
    with _lock:
        return _dados.get(chave)


def carregar(chave: str):
    """Carrega do disco ou da rede (bloqueante; usar num fio)."""
    with _lock:
        if chave in _dados:
            return _dados[chave]
    try:
        dados = _ler(chave)
    except Exception:
        try:                          # disco estragado: tenta outra vez a rede
            dados = _descarregar(chave)
        except Exception:
            dados = None
    with _lock:
        _dados[chave] = dados
    return dados


def _indexar():
    """Constrói os indícios de agua (só uma vez, no fio do Tk e uma vez só)."""
    global _caixas, _por_lat, _buckets
    aneis = aneis_agua()
    if not aneis:
        return
    caixas = []
    por_lat = []
    for i, anel in enumerate(aneis):
        xs = [p[0] for p in anel]
        ys = [p[1] for p in anel]
        caixas.append((min(xs), min(ys), max(xs), max(ys), i))
        n = len(anel)
        j = n - 1
        for k in range(n):
            y0, y1 = anel[k][1], anel[j][1]
            lo, hi = (y0, y1) if y0 <= y1 else (y1, y0)
            if hi > lo:
                x0, x1 = anel[k][0], anel[j][0]
                a, b = (x0, x1) if x0 <= x1 else (x1, x0)
                por_lat.append((lo, hi, i, a, b))
            j = k
    por_lat.sort()
    inicios = [item[0] for item in por_lat]
    buckets = []
    lat = -90.0
    while lat < 90.0:
        topo = lat + BUCKET_ALTURA
        i = bisect.bisect_left(inicios, lat)
        golpe = []
        while i < len(por_lat) and por_lat[i][0] < topo:
            lo, hi, ind, a, b = por_lat[i]
            if hi >= lat:
                golpe.append((a, b, ind))
            i += 1
        buckets.append(golpe)
        lat = topo
    _caixas = caixas
    _por_lat = [item[0] for item in por_lat]
    _buckets = buckets


def aneis_na_vista(lon0, lon1, lat0, lat1):
    """Aneis de agua que tocam a caixa pedida (indice espacial)."""
    if _caixas is None:
        _indexar()
    if not _caixas:
        return []
    agua = aneis_agua() or []
    ids = set()
    for bx0, by0, bx1, by1, i in _caixas:
        if bx0 <= lon1 and bx1 >= lon0 and by0 <= lat1 and by1 >= lat0:
            ids.add(i)
    return [agua[i] for i in sorted(ids)]


def _lacadas(lon, lat):
    """Indices dos aneis cujo lado corta a latitude (regra par/impar)."""
    if _caixas is None:
        _indexar()
    if _por_lat is None or not _buckets:
        return ()
    k = int((lat + 90.0) / BUCKET_ALTURA)
    if k < 0 or k >= len(_buckets):
        return ()
    return [ind for a, b, ind in _buckets[k] if a <= lon < b]


def em_agua(lon, lat):
    """O ponto cai dentro de um anel de agua? (regra par/impar, como o site)"""
    aneis = aneis_agua()
    if not aneis:
        return False
    return (len(_lacadas(lon, lat)) % 2) == 1


def agua_no_troco(lon_a, lat_a, lon_b, lat_b):
    """O segmento passa por agua? Ver o ponto medio (e a quarta parte) basta:
    as estradas do jogo rodam a agua em vez de a atravessar."""
    mx, my = (lon_a + lon_b) / 2.0, (lat_a + lat_b) / 2.0
    if em_agua(mx, my):
        return True
    mx = (lon_a + mx) / 2.0
    my = (lat_a + my) / 2.0
    return em_agua(mx, my)


def carregar_em_fundo(chave: str) -> threading.Thread:
    def tarefa():
        carregar(chave)
    fio = threading.Thread(target=tarefa, name="geo-" + chave, daemon=True)
    fio.start()
    return fio


# A conversao do GeoJSON (42 mil pontos) demora dezenas de milissegundos e o
# mapa pede a camada a cada troca de vista: faz-se uma vez e guarda-se.
_aguas = []
_poligonos = []
_paises = []
_paragens = []
# indices: aneis de agua por caixa (para pintar a vista) e vertices do mar por
# latitude (para saber se um troco de recta atravessa a agua)
_caixas = None            # lista de (x0, y0, x1, y1, anel)
_por_lat = None           # [(lat, indice do anel, x)] ordenado por latitude
_buckets = None           # [(lat, [(x0, x1) dos aneis, x0, x1, indice])] por faixa
BUCKET_ALTURA = 0.25      # graus; 232 aneis do mundo divididos por faixa


def poligonos_agua():
    """Agua dos tiles do mapa, já dividida por poligonos.

    Ficou sem uso quando o mapa nativo do HaulMP saiu da app; fica porque
    custa nada e o site descreve assim a feicao (o mar com os continentes
    como buracos).
    """
    dados = obter("water")
    if not dados:
        return None
    if _poligonos:
        return _poligonos
    try:
        for feicao in dados.get("features", ()):
            geom = feicao.get("geometry") or {}
            coords = geom.get("coordinates")
            if not coords:
                continue
            grupos = coords if geom.get("type") == "MultiPolygon" else [coords]
            for grupo in grupos:
                aneis = []
                for anel in grupo:
                    pontos = [(float(p[0]), float(p[1])) for p in anel if len(p) >= 2]
                    if len(pontos) >= 3:
                        aneis.append(pontos)
                if aneis:
                    _poligonos.append(aneis)
    except Exception:
        return None
    return _poligonos or None


def aneis_agua():
    """Lista de aneis (lon, lat) da agua: lagos, rios e mar."""
    dados = obter("water")
    if not dados:
        return None
    if _aguas:
        return _aguas
    poligonos = poligonos_agua()
    if not poligonos:
        return None
    if not _aguas:
        for grupo in poligonos:
            _aguas.extend(grupo)
    return _aguas or None


def linhas_paises():
    """Lista de linhas (lon, lat) das fronteiras entre paises."""
    dados = obter("countries")
    if not dados:
        return None
    if _paises:
        return _paises
    linhas = []
    try:
        for feicao in dados.get("features", ()):
            geom = feicao.get("geometry") or {}
            tipo = geom.get("type")
            coords = geom.get("coordinates")
            if not coords:
                continue
            multi = coords if tipo == "MultiLineString" else [coords]
            for linha in multi:
                pontos = [(float(p[0]), float(p[1])) for p in linha if len(p) >= 2]
                if len(pontos) >= 2:
                    linhas.append(pontos)
    except Exception:
        return None
    _paises.extend(linhas)
    return linhas or None


def paragens():
    """Paragens de autocarro (lon, lat, cidade) para o mapa."""
    dados = obter("bus")
    if not dados:
        return None
    if _paragens:
        return _paragens
    saida = []
    try:
        for feicao in dados.get("features", ()):
            geom = feicao.get("geometry") or {}
            coords = geom.get("coordinates") or ()
            if len(coords) < 2:
                continue
            props = feicao.get("properties") or {}
            saida.append((float(coords[0]), float(coords[1]), props.get("city") or ""))
    except Exception:
        return None
    _paragens.extend(saida)
    return saida or None