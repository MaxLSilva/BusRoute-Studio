# -*- coding: utf-8 -*-
"""Mapa real do ETS2: estradas, cidades, ferries e eventos.

O mapa do HaulMP serve as estradas do jogo como tiles vectoriais. Esta camada
busca os tiles em segundo plano, guarda-os em cache (memoria + disco) e
devolve listas de tracos prontos a desenhar, para que o desenho no canvas
nunca espere pela rede.
"""
from __future__ import annotations

import os
import pickle
import queue
import threading
import time
import urllib.request

from . import vectortile

# --------------------------------------------------------- pool de descodificacao
# Descodificar um tile e trabalho pesado de CPU em Python puro. Se muitos fios o
# fizerem ao mesmo tempo, o fio do Tk (que cria e pinta os widgets) fica a espera
# do GIL e a interface da saltos. _TILE_WAKE impede mais de um tile por vez.
_TILE_GATE = threading.Lock()
_TILE_WAKE = threading.BoundedSemaphore(1)

BASE = "https://map.haulmp.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
MIN_ZOOM = 3
MAX_ZOOM = 14
CACHE_DIR = os.path.join(os.path.expanduser("~"), "AppData", "Local", "BusRouteETS2", "tiles")
# Versao do formato do cache descodificado: mudou o parser (ex.: extent por
# camada), sobe o numero para o cache antigo ser ignorado.
_GEOMS_VERSAO = 6

# Classes de estrada que interessam ao desenho, do mais largo ao mais estreito.
ROAD_CLASSES = ("freeway", "divided", "local")



# O servico de tiles da HaulMP so serve zooms ate 9: acima disso as respostas
# vem vazias ou com erro e o mapa nunca ficava pronto.
MAX_ZOOM_SERVIDO = 9


def tiles_for(lon_min, lon_max, lat_min, lat_max, z):
    """Tiles (x, y) que cobrem a vista num zoom."""
    n = 2 ** z
    x0, y0 = vectortile.lonlat_to_tile(lon_min, lat_max, z)
    x1, y1 = vectortile.lonlat_to_tile(lon_max, lat_min, z)
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def _download(z, x, y):
    url = "%s/tiles/%d/%d/%d.pbf" % (BASE, z, x, y)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=12) as resp:
        return resp.read()


class TileCache:
    """Guarda tiles em memoria e em disco; busca em fio de fundo."""

    def __init__(self, workers=2):
        self._mem = {}
        self._pending = set()
        self._inflight = set()
        self._done = set()          # ja em _mem (ou vazio legitimo): nao repetir o parse
        self._queue = queue.Queue()
        self._lock = threading.Lock()
        self._workers = []
        self.fetched = 0
        self.failed = 0
        self._promover_limite = 0.0   # instante ate ao qual peek() pode ler do disco
        self._promover_ms = 40.0
        self._stopped = False
        for _ in range(workers):
            t = threading.Thread(target=self._run, daemon=True)
            t.start()
            self._workers.append(t)

    # -- leitura ---------------------------------------------------------
    def _promover(self, z, x, y, max_bytes=600_000, deadline=None):
        """Costura, uma vez, um tile já em disco para a memoria.

        Era isto que faltava: os tiles vem para o disco (por vezes centenas de
        milhares) mas ficavam a espera dos fios de fundo, que só decodificam o
        que lhes e pedido. Assim a primeira vista de uma zona já carregada não
        espera pela rede.
        """
        if deadline is None:
            deadline = self._promover_limite
        if time.time() >= deadline:
            return None                  # orcamento da vista esgotado
        tamanho = self._size_disk(z, x, y)
        if tamanho is None or tamanho > max_bytes:
            return None
        data = self._read_disk(z, x, y)
        if data is None:
            return None
        with self._lock:
            self._mem[(z, x, y)] = data
            self._done.add((z, x, y))
        return data

    def peek(self, z, x, y, disco=True):
        """Geometrias apenas se já estiverem na memoria.

        Decodificar um tile no fio do Tk bloqueava a interface; aqui nunca se
        decodifica, mas a primeira vista de uma zona que já esta em disco e
        costurada uma unica vez, com um limite de tempo por vista, para o mapa
        aparecer completo mesmo sem rede. O resto fica para os fios de fundo.
        """
        with self._lock:
            data = self._mem.get((z, x, y))
        if data is not None:
            return data
        if not disco:
            return None                 # so memoria: nunca trava no fio do Tk
        return self._promover(z, x, y)

    def get(self, z, x, y):
        """Geometrias do tile, ou None se ainda não esta pronto."""
        key = (z, x, y)
        with self._lock:
            if key in self._mem:
                return self._mem[key]
        data = self._read_disk(z, x, y)
        if data is not None:
            with self._lock:
                self._mem[key] = data
            return data
        return None

    def request(self, z, x, y):
        key = (z, x, y)
        with self._lock:
            if key in self._mem or key in self._pending or key in self._inflight or key in self._done:
                return
            self._pending.add(key)
        self._queue.put(key)

    def tiles_of(self, lon_min, lon_max, lat_min, lat_max, z):
        return tiles_for(lon_min, lon_max, lat_min, lat_max, z)

    def preload(self, lon_min, lon_max, lat_min, lat_max, zooms, limit=260):
        """Pede uma area inteira (usado para pre-carregar o mapa da europa)."""
        asked = 0
        for z in zooms:
            for x, y in tiles_for(lon_min, lon_max, lat_min, lat_max, z):
                if asked >= limit:
                    return asked
                self.request(z, x, y)
                asked += 1
        return asked

    def ready(self, z, x, y):
        with self._lock:
            return (z, x, y) in self._mem

    def pending(self):
        with self._lock:
            return len(self._pending)

    def pending_keys(self):
        with self._lock:
            return set(self._pending)

    def in_memory(self):
        with self._lock:
            return set(self._mem)

    # -- disco ------------------------------------------------------------
    def _path(self, z, x, y):
        return os.path.join(CACHE_DIR, "%d" % z, "%d" % x, "%d.bin" % y)

    def _path_geoms(self, z, x, y):
        return os.path.join(CACHE_DIR, "geoms%d" % _GEOMS_VERSAO, "%d" % z,
                            "%d" % x, "%d.pkl" % y)

    def _read_disk(self, z, x, y):
        """Le o tile e devolve as geometrias descodificadas.

        Guarda tambem o RESULTADO descodificado em disco (pickle): o parse de
        protobuf em Python puro e o maior ladrão de GIL da aplicação — repetir
        a cada leitura fazia a interface engasgar sempre que uma zona voltava
        ao ecrã. Com o cache descodificado, a releitura e um load nativo.
        """
        gpath = self._path_geoms(z, x, y)
        try:
            with open(gpath, "rb") as fh:
                data = pickle.load(fh)
            with self._lock:
                self._mem[(z, x, y)] = data
            return data
        except Exception:
            pass
        path = self._path(z, x, y)
        try:
            with open(path, "rb") as fh:
                raw = fh.read()
        except OSError:
            return None
        try:
            data = vectortile.parse_tile(raw, z, x, y)
        except Exception:
            return None
        try:
            gpdir = os.path.dirname(gpath)
            os.makedirs(gpdir, exist_ok=True)
            tmp = gpath + ".tmp"
            with open(tmp, "wb") as fh:
                pickle.dump(data, fh, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp, gpath)
        except OSError:
            pass
        with self._lock:
            self._mem[(z, x, y)] = data
        return data

    def covered(self, z, boxes):
        """Todos os tiles da lista já estão em memoria ou no disco?

        O mapa da terra firme precisa dos tiles inteiros antes de desenhar;
        sem esta pergunta ele esperava (1,2 s) por cada pedido, mesmo quando
        não havia nada guardado para essa vista.
        """
        for x, y in boxes:
            if (z, x, y) in self._mem:
                continue
            if not os.path.exists(self._path(z, x, y)):
                return False
        return True

    def _guardar_geoms(self, z, x, y, data):
        """Guarda as geometrias descodificadas (releitura = load nativo)."""
        if not data:
            return
        gpath = self._path_geoms(z, x, y)
        try:
            os.makedirs(os.path.dirname(gpath), exist_ok=True)
            tmp = gpath + ".tmp"
            with open(tmp, "wb") as fh:
                pickle.dump(data, fh, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp, gpath)
        except OSError:
            pass

    def _size_disk(self, z, x, y):
        try:
            return os.path.getsize(self._path(z, x, y))
        except OSError:
            return None

    def _write_disk(self, z, x, y, raw):
        if not raw:
            return
        path = self._path(z, x, y)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(raw)
            os.replace(tmp, path)
        except OSError:
            pass

    # -- fio ---------------------------------------------------------------
    def _run(self):
        while not self._stopped:
            key = self._queue.get()
            if key is None or self._stopped:
                return                       # paragem: nao decodificar o que ficou na fila
            # um tile pesado de cada vez: o Tk nunca perde a vez para varios
            with _TILE_WAKE:
                self._decode(key)

    def _decode(self, key):
        z, x, y = key
        # reserva o tile para ESTE fio antes de o decodificar. Antes so entrava em
        # _mem no fim, por isso os outros fios pediam o mesmo tile enquanto isso e
        # um unico parse de 623 tiles foi repetido 29881 vezes.
        with self._lock:
            if key in self._mem or key in self._inflight or key in self._done:
                self._pending.discard(key)
                return
            self._inflight.add(key)
        try:
            self._decode_one(z, x, y)
        finally:
            with self._lock:
                self._inflight.discard(key)

    def _decode_one(self, z, x, y):
        key = (z, x, y)
        with self._lock:
            if key in self._done:
                self._pending.discard(key)
                return
        data = self._read_disk(z, x, y)      # ja em cache de disco?
        if data is not None or z > MAX_ZOOM_SERVIDO:
            with self._lock:
                self._pending.discard(key)
            return
        raw = b""
        try:
            raw = _download(z, x, y)
        except Exception:
            with self._lock:
                self.failed += 1
                self._pending.discard(key)
            return
        if self._stopped:
            return                           # a app fechou: nem vale a pena decodificar
        data = []
        if raw:
            try:
                data = vectortile.parse_tile(raw, z, x, y)
            except Exception:
                data = []
            self._write_disk(z, x, y, raw)
            self._guardar_geoms(z, x, y, data)
        # Resposta vazia, ou so com o traco de cobertura do servico: nao e um
        # tile que se possa desenhar. Fica dado como resolvido (nao se volta a
        # pedir nesta sessao), mas nao se guarda no disco: em disco, um ficheiro
        # inexistente e "por chegar" para always covered(), e um tile de mar
        # (vazio) ou de cobertura so faria o mapa nunca aceitar uma vista
        # inteira. Na memoria continua a contar como encontrado para a camada
        # das estradas.
        if raw and self._aproveitavel(data):
            pass
        else:
            with self._lock:
                self._done.add(key)
                self._mem[key] = data
                self._pending.discard(key)
            return
        with self._lock:
            self._mem[key] = data
            self._done.add(key)
            self._pending.discard(key)
            self.fetched += 1

    @staticmethod
    def _aproveitavel(data):
        """O tile tem algo que se possa desenhar (não só a cobertura)?"""
        for g in data or ():
            tipo = (g.get("props") or {}).get("type")
            if tipo in ("road", "ferry", "city", "mapArea") or tipo in ("train", "country"):
                return True
        return False

    def stop(self):
        self._stopped = True
        # limpa a fila antes das sentinelas: 6 fios a decodificar dezenas de tiles
        # ja pedidos seguravam o GIL e a app levava segundos a fechar
        try:
            while True:
                self._queue.get_nowait()
        except queue.Empty:
            pass
        for _ in self._workers:
            self._queue.put(None)


# -- geometrias para desenho ---------------------------------------------------
def collect(tiles, want=("road", "ferry", "city")):
    """Separa os tracos prontos a desenhar por tipo e classe de estrada."""
    roads = []
    ferries = []
    cities = []
    for geoms in tiles:
        if not geoms:
            continue
        for g in geoms:
            props = g["props"]
            kind = props.get("type")
            if kind == "road":
                cls = props.get("roadType") or "local"
                if cls not in ROAD_CLASSES:
                    cls = "local"
                (roads if props.get("hidden") in (None, 0) else ferries).append(
                    (cls, g["rings"]))
            elif kind == "ferry":
                ferries.append(("ferry", g["rings"]))
            elif kind == "city":
                name = props.get("name")
                if not name:
                    continue
                rank = props.get("scaleRank") or 10
                for ring in g["rings"]:
                    cities.append((name, ring[0][0], ring[0][1], rank))
    return roads, ferries, cities
