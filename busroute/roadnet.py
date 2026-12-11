"""Grafo de estradas reais do ETS2, construido a partir dos tiles do HaulMP.

A rota do plano liga cidades por distancias de estrada aproximadas; quando o
mapa mostra as vias verdadeiras do jogo, o tracado em linha reta "voa" fora
das estradas. Este modulo monta um grafo com a propria malha do mapa (classes
freeway/divided/local), fixa cada ponto da rota na estrada mais proxima e
devolve a polilinha exacta das vias -- por isso a rota fica milimetricamente
sobre as estradas: usa os mesmos vertices que o mapa desenha.

As vias vem cortadas em bocados cujas pontas encostam umas nas outras sem
coincidir (cruzamentos, mudancas de tile). Por isso, alem de fundir vertices
coincidentes numa grade, o montar solda cada ponta solta ao segmento mais
proximo, partindo-o no ponto de encosto: e essa soldadura que transforma
centenas de ilhas numa rede continente.
"""
from __future__ import annotations

import heapq
import math
import time

from . import gamemap

# Grade de discretizacao: funde vertices coincidentes de aneis diferentes.
# 1 unidade = 1/4000 grau: ~28 m em longitude, ~22 m em latitude.
_GRADE = 4000.0

# Classes de via que entram no grafo (da propria malha vectorial do HaulMP)
CLASSES = ("freeway", "divided", "local")

# local paga mais por km: entre duas estradas parecidas, a principal ganha
PENALIZACAO_LOCAL = 1.30

# encosto maximo de uma ponta solta a um segmento, em km (soldadura de juntas)
_ENCANCO_KM = 0.20

_RAIO_TERRA = 6371.0


def km_entre(lon1, lat1, lon2, lat2):
    """Distancia de estrada aproximada (equirectangular, suficiente a escala)."""
    lat_m = math.radians((lat1 + lat2) / 2.0)
    dx = math.radians(lon2 - lon1) * math.cos(lat_m) * _RAIO_TERRA
    dy = math.radians(lat2 - lat1) * _RAIO_TERRA
    return math.hypot(dx, dy)


_km_entre = km_entre   # nome interno historico


def _chave(lon, lat):
    return (int(round(lon * _GRADE)), int(round(lat * _GRADE)))


def _ponto_segmento(lon, lat, lon1, lat1, lon2, lat2):
    """Projeccao de um ponto no segmento: (dist_km, t, lon_proj, lat_proj)."""
    lat_m = math.radians((lat1 + lat2) / 2.0)
    cos_m = math.cos(lat_m)
    ax = math.radians(lon1 - lon) * cos_m * _RAIO_TERRA
    ay = math.radians(lat1 - lat) * _RAIO_TERRA
    bx = math.radians(lon2 - lon) * cos_m * _RAIO_TERRA
    by = math.radians(lat2 - lat) * _RAIO_TERRA
    dx, dy = bx - ax, by - ay
    comp2 = dx * dx + dy * dy
    t = 0.0 if comp2 <= 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / comp2))
    px, py = ax + dx * t, ay + dy * t
    return (math.hypot(px, py), t, lon1 + (lon2 - lon1) * t, lat1 + (lat2 - lat1) * t)


class RedeEstradas:
    """Grafo simetrico de nos reais das vias do mapa."""

    def __init__(self):
        self.nos = {}      # chave -> (lon, lat)
        self.adj = {}      # chave -> {chave_vizinha: peso_km}
        self._indice = None   # quadrados de 0.05 grau -> chaves (busca espacial)
        self._PASSO_INDICE = 0.05

    # ------------------------------------------------------------- construcao
    def montar(self, brutos, rodadas=6):
        """Monta o grafo e solda as pontas soltas nos segmentos vizinhos.

        ``brutos`` são segmentos (lon1, lat1, lon2, lat2, fator). Funde
        vertices na grade e, em cada rodada, projeta cada ponta de grau 1 no
        segmento mais proximo (a menos de ``_ENCANCO_KM``), partindo-o no
        ponto de encosto e ligando a ponta a juncao. As rodadas ACUMULAM: uma
        soldadura de uma rodada abre encostos novos para a seguinte, e e essa
        propagação que transforma as ilhas numa rede continente.
        """
        self.nos.clear()
        self.adj.clear()
        self._indice = None
        ativos = []
        for lon1, lat1, lon2, lat2, fator in brutos:
            ka, kb = _chave(lon1, lat1), _chave(lon2, lat2)
            if ka == kb:
                continue
            peso = km_entre(lon1, lat1, lon2, lat2) * fator
            if peso <= 0:
                continue
            ativos.append([ka, kb, peso])
            self.nos.setdefault(ka, (lon1, lat1))
            self.nos.setdefault(kb, (lon2, lat2))
        if not ativos:
            return 0
        soldas = 0
        for _ in range(rodadas):
            time.sleep(0)          # cede o GIL: o fio do Tk nao perde a vez
            n = self._soldar(ativos)
            soldas += n
            if n == 0:
                break
        for ka, kb, peso in ativos:
            va = self.adj.setdefault(ka, {})
            if peso < va.get(kb, float("inf")):
                va[kb] = peso
            vb = self.adj.setdefault(kb, {})
            if peso < vb.get(ka, float("inf")):
                vb[ka] = peso
        pontes = self._pontear()
        self._indice = None
        return soldas + pontes

    def _pontear(self, alcance_km=1.0):
        """Liga cada ponta solta ao no mais proximo por uma aresta curta.

        As pontas que a soldadura não resolve ficam a menos de um quilometro
        umas das outras; uma aresta direta nessas juntas devolve a
        continuidade a rede sem inventar desvios grandes.
        """
        if not self.adj:
            return 0
        self._indexar()
        passo = self._PASSO_INDICE
        pontas = [k for k, viz in self.adj.items() if len(viz) == 1]
        pontes = 0
        alcance = max(1, int(math.ceil(alcance_km / 1.11 / passo)))
        for k in pontas:
            if len(self.adj.get(k, {})) != 1:
                continue          # uma ponta anterior ja a ligou
            lon, lat = self.nos[k]
            bx, by = math.floor(lon / passo), math.floor(lat / passo)
            vizinhos = set(self.adj.get(k, ()))
            melhor = None
            d_melhor = alcance_km
            for r in range(alcance + 1):
                for dx in range(-r, r + 1):
                    borda = abs(dx) == r
                    ys = range(-r, r + 1) if borda else ((-r,) if r else (0,))
                    for dy in ys:
                        for j in self._indice.get((bx + dx, by + dy), ()):
                            if j == k or j in vizinhos:
                                continue
                            no = self.nos[j]
                            d = km_entre(lon, lat, no[0], no[1])
                            if d < d_melhor:
                                d_melhor, melhor = d, j
                if melhor is not None:
                    break
            if melhor is None:
                continue
            va = self.adj.setdefault(k, {})
            if d_melhor < va.get(melhor, float("inf")):
                va[melhor] = d_melhor
            vb = self.adj.setdefault(melhor, {})
            if d_melhor < vb.get(k, float("inf")):
                vb[k] = d_melhor
            pontes += 1
        return pontes

    def _soldar(self, ativos):
        """Solda pontas de grau 1 ao segmento mais proximo; parte esse segmento.

        O indice rasteriza cada segmento por TODAS as celulas que atravessa
        (indexar só as pontas obrigava a procurar num raio largo de celulas e
        custava milhoes de projecoes). A projecao e feita inline, em graus
        equivalentes (lon x cos do meio do segmento), sem tuplos nem chamadas
        no ciclo quente: o build de Lisboa-Madrid passou de ~15 s para ~2 s.
        """
        passo = 0.005
        indice = {}
        for i, s in enumerate(ativos):
            lon1, lat1 = self.nos[s[0]]
            lon2, lat2 = self.nos[s[1]]
            passos = int(math.ceil(max(abs(lon2 - lon1), abs(lat2 - lat1)) / passo)) + 1
            ultima = None
            for j in range(passos + 1):
                f = j / passos
                cel = (math.floor((lon1 + (lon2 - lon1) * f) / passo),
                       math.floor((lat1 + (lat2 - lat1) * f) / passo))
                if cel != ultima:
                    indice.setdefault(cel, []).append(i)
                    ultima = cel
        grau = {}
        for ka, kb, _ in ativos:
            grau[ka] = grau.get(ka, 0) + 1
            grau[kb] = grau.get(kb, 0) + 1
        soldas = 0
        nos = self.nos
        graus_enc = _ENCANCO_KM / 111.19479      # alcance de encosto em graus
        enc2 = graus_enc * graus_enc
        alcance = max(1, int(math.ceil(graus_enc / passo)))
        for k, g in list(grau.items()):
            if g != 1 or k not in nos:
                continue
            lon, lat = nos[k]
            bx, by = math.floor(lon / passo), math.floor(lat / passo)
            melhor = None
            md2 = enc2
            vistos = set()
            for dx in range(-alcance, alcance + 1):
                for dy in range(-alcance, alcance + 1):
                    for i in indice.get((bx + dx, by + dy), ()):
                        if i in vistos:
                            continue
                        vistos.add(i)
                        s = ativos[i]
                        if s is None or s[0] == k or s[1] == k:
                            continue
                        lon1, lat1 = nos[s[0]]
                        lon2, lat2 = nos[s[1]]
                        co = math.cos((lat1 + lat2) * 0.008726646259971648)  # rad(0.5 grau)
                        ax = (lon1 - lon) * co
                        ay = lat1 - lat
                        dxs = (lon2 - lon1) * co
                        dys = lat2 - lat1
                        comp2 = dxs * dxs + dys * dys
                        if comp2 <= 0.0:
                            continue
                        t = -(ax * dxs + ay * dys) / comp2
                        if t < 0.0:
                            t = 0.0
                        elif t > 1.0:
                            t = 1.0
                        qx = ax + dxs * t
                        qy = ay + dys * t
                        d2 = qx * qx + qy * qy
                        if d2 < md2:
                            md2 = d2
                            melhor = (i, t)
            if melhor is None:
                continue
            i, t = melhor
            d_melhor = math.sqrt(md2) * 111.19479
            s = ativos[i]
            ka, kb, peso = s[0], s[1], s[2]
            lon1, lat1 = nos[ka]
            lon2, lat2 = nos[kb]
            px = lon1 + (lon2 - lon1) * t
            py = lat1 + (lat2 - lat1) * t
            kj = _chave(px, py)
            if kj == k:
                continue
            nos.setdefault(kj, (px, py))
            if kj == ka or kj == kb:
                # o encosto cai na ponta do proprio segmento: basta a aresta
                # curta k->ponta (era o caso mais comum, e estava a ser rejeitado)
                alvo = ka if kj == ka else kb
                ativos.append([k, alvo, d_melhor])
                grau[k] = grau.get(k, 0) + 1
                grau[alvo] = grau.get(alvo, 0) + 1
                soldas += 1
                continue
            # parte o segmento no encosto e LIGA a ponta solta a juncao:
            # sem esta aresta curta a ponta continuava solta e a rede ficava
            # em ilhas (foi exactamente o que se via: Lisboa num lado, Madrid noutro)
            p1, p2 = peso * t, peso * (1.0 - t)
            ativos[i] = [ka, kj, p1]
            ativos.append([kj, kb, p2])
            ativos.append([k, kj, d_melhor])
            balde = (math.floor(px / passo), math.floor(py / passo))
            indice.setdefault(balde, []).append(len(ativos) - 2)
            indice.setdefault(balde, []).append(len(ativos) - 1)
            soldas += 1
        return soldas

    def _indexar(self):
        if self._indice is not None:
            return
        indice = {}
        passo = self._PASSO_INDICE
        for k, (lon, lat) in self.nos.items():
            indice.setdefault((math.floor(lon / passo), math.floor(lat / passo)), []).append(k)
        self._indice = indice

    def aproximar(self, lon, lat, raio=1.2):
        """No do grafo mais proximo, por busca em aneis de quadrados de 0.05 grau.

        Devolve a chave do no, ou None se não houver estrada num raio de
        ``raio`` graus. As cidades assentam em vias, por isso a busca raramente
        passa dos primeiros aneis.
        """
        self._indexar()
        passo = self._PASSO_INDICE
        bx, by = math.floor(lon / passo), math.floor(lat / passo)
        alcance = max(1, int(math.ceil(raio / passo)))
        for r in range(alcance + 1):
            melhor = None
            d_melhor = float("inf")
            for dx in range(-r, r + 1):
                borda = abs(dx) == r
                ys = range(-r, r + 1) if borda else ((-r,) if r else (0,))
                for dy in ys:
                    for k in self._indice.get((bx + dx, by + dy), ()):
                        no = self.nos[k]
                        d = km_entre(lon, lat, no[0], no[1])
                        if d < d_melhor:
                            d_melhor = d
                            melhor = k
            if melhor is not None:
                return melhor
        return None

    def caminho(self, a, b):
        """A* de ``a`` a ``b``; devolve lista de chaves, ou None se falhar."""
        if a not in self.nos or b not in self.nos:
            return None
        if a == b:
            return [a]
        lon_b, lat_b = self.nos[b]
        aberta = [(km_entre(self.nos[a][0], self.nos[a][1], lon_b, lat_b), 0.0, a)]
        veio = {a: None}
        custo = {a: 0.0}
        while aberta:
            _, g, atual = heapq.heappop(aberta)
            if atual == b:
                trilha = [atual]
                while veio[atual] is not None:
                    atual = veio[atual]
                    trilha.append(atual)
                trilha.reverse()
                return trilha
            if g > custo.get(atual, float("inf")):
                continue
            for vizinho, peso in self.adj.get(atual, {}).items():
                novo = g + peso
                if novo < custo.get(vizinho, float("inf")):
                    custo[vizinho] = novo
                    veio[vizinho] = atual
                    heapq.heappush(aberta, (novo + km_entre(self.nos[vizinho][0],
                                                            self.nos[vizinho][1], lon_b, lat_b),
                                            novo, vizinho))
        return None

    def total_nos(self):
        return len(self.nos)


def construir(geomas, classes=CLASSES):
    """Monta a rede a partir de geometrias de tiles já decodificadas."""
    brutos = []
    for geoms in geomas:
        if not geoms:
            continue
        estradas, _, _ = gamemap.collect((geoms,))
        for cls, aneis in estradas:
            if cls not in classes:
                continue
            fator = PENALIZACAO_LOCAL if cls == "local" else 1.0
            for anel in aneis:
                if not isinstance(anel, (list, tuple)) or len(anel) < 2:
                    continue
                try:
                    for (lon1, lat1), (lon2, lat2) in zip(anel, anel[1:]):
                        brutos.append((lon1, lat1, lon2, lat2, fator))
                except (TypeError, ValueError):
                    continue    # anel mal formado: salta, nunca rebenta
    rede = RedeEstradas()
    rede.montar(brutos)
    return rede


def traco_na_estrada(rede, waypoints, raio=1.2):
    """Liga cada ponto da rota ao proximo pelo grafo.

    Devolve a lista completa de (lon, lat) por cima das estradas, ou None se
    algum ponto não encontrar estrada por perto (a vista entao mantem o
    tracado que já tem). Um tramo que falhe entra como linha direta, para a
    rota nunca se partir.
    """
    if rede is None or not waypoints:
        return None
    fixos = []
    for lon, lat in waypoints:
        k = rede.aproximar(lon, lat, raio)
        if k is None:
            return None
        fixos.append(k)
    linha = []
    for i in range(len(fixos) - 1):
        trilha = rede.caminho(fixos[i], fixos[i + 1])
        if trilha is None:
            # tramo sem ligacao viavel: desenha direto e segue
            if not linha:
                linha.append(waypoints[i])
            linha.append(waypoints[i + 1])
            continue
        parte = [rede.nos[k] for k in trilha]
        if i > 0:
            parte = parte[1:]
        linha.extend(parte)
    if len(linha) < 2:
        return None
    return linha