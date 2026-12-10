import collections, math, time
from busroute import gamemap, roadnet

LIS = (-9.14, 38.72); MAD = (-3.70, 40.42)
cache = gamemap.TileCache(workers=8)
z = 9
caixa = gamemap.tiles_for(-9.3, -3.6, 38.6, 40.5, z)
geoms = [cache.get(z, x, y) for (x, y) in caixa]
cache.stop()

rede = roadnet.RedeEstradas()
brutos = []
for geoms_i in geoms:
    if not geoms_i: continue
    e, _, _ = gamemap.collect((geoms_i,))
    for cls, aneis in e:
        fator = roadnet.PENALIZACAO_LOCAL if cls == "local" else 1.0
        for anel in aneis:
            for (l1, la1), (l2, la2) in zip(anel, anel[1:]):
                brutos.append((l1, la1, l2, la2, fator))

# montar SEM soldar
soldas = rede.montar(brutos, rodadas=1)
grau = collections.Counter()
for ka, kb, p in ((k, v, 1) for k, viz in rede.adj.items() for v in viz):
    grau[ka] += 1
pontas = [k for k, g in grau.items() if g == 1]
print("nos=%d pontas=%d soldas=%d" % (rede.total_nos(), len(pontas), soldas))
# distancia de cada ponta ao segmento mais proximo (nao o seu)
dists = []
passo = 0.02
indice = {}
for i, s in enumerate(rede.adj.items()):
    pass
# reconstruir segmentos a partir de adj
segs = []
for ka, viz in rede.adj.items():
    for kb in viz:
        if ka < kb:
            segs.append((ka, kb))
indice = {}
for i, (ka, kb) in enumerate(segs):
    for k in (ka, kb):
        lon, lat = rede.nos[k]
        indice.setdefault((math.floor(lon/passo), math.floor(lat/passo)), []).append(i)
for k in pontas[:2000]:
    lon, lat = rede.nos[k]
    bx, by = math.floor(lon/passo), math.floor(lat/passo)
    melhor = 1e9
    for dx in (-1,0,1):
        for dy in (-1,0,1):
            for i in indice.get((bx+dx, by+dy), ()):
                ka2, kb2 = segs[i]
                if ka2 == k or kb2 == k: continue
                d, t, px, py = roadnet._ponto_segmento(lon, lat, *(rede.nos[ka2]+rede.nos[kb2]))
                if d < melhor: melhor = d
    dists.append(melhor)
dists.sort()
n = len(dists)
print("dist ponta->segmento: p50=%.0fm p75=%.0fm p90=%.0fm p99=%.0fm max=%.0fm" %
      (dists[n//2]*1000, dists[int(n*0.75)]*1000, dists[int(n*0.9)]*1000, dists[int(n*0.99)]*1000, dists[-1]*1000))
