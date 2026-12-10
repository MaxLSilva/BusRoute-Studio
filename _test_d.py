import time
from busroute import gamemap, roadnet

LIS = (-9.14, 38.72); MAD = (-3.70, 40.42)
cache = gamemap.TileCache(workers=6)
z = 6
caixa = gamemap.tiles_for(-9.3, -3.6, 38.6, 40.5, z)
geoms = []
for (x, y) in caixa:
    g = cache.get(z, x, y)
    t0 = time.time()
    while g is None and time.time() - t0 < 30:
        cache.request(z, x, y); time.sleep(0.3)
        g = cache.get(z, x, y)
    geoms.append(g)
cache.stop()

# contagem de bruto
estradas, ferries, cities = gamemap.collect(tuple(geoms))
n_aneis = sum(len(a) for _, a in estradas)
n_pts = sum(len(a) for _, aneis in estradas for a in aneis)
print("aneis=%d pontos=%d" % (n_aneis, n_pts))
comp_por_anel = 0
for cls, aneis in estradas[:5]:
    print("exemplo", cls, aneis[0][:6] if aneis else None)

rede = roadnet.RedeEstradas()
brutos = []
for geoms in geoms:
    if not geoms: continue
    e, _, _ = gamemap.collect((geoms,))
    for cls, aneis in e:
        fator = roadnet.PENALIZACAO_LOCAL if cls == "local" else 1.0
        for anel in aneis:
            for (l1, la1), (l2, la2) in zip(anel, anel[1:]):
                brutos.append((l1, la1, l2, la2, fator))
print("brutos:", len(brutos))
t0 = time.time()
soldas = rede.montar(brutos)
print("soldas=%d nos=%d em %.1fs" % (soldas, rede.total_nos(), time.time()-t0))
ka = rede.aproximar(*LIS); kb = rede.aproximar(*MAD)
print("snap LIS", ka, "MAD", kb)
# componentes
comp_of = {}; cid = 0
for k in rede.nos:
    if k in comp_of: continue
    cid += 1
    pilha = [k]
    while pilha:
        u = pilha.pop()
        if u in comp_of: continue
        comp_of[u] = cid
        pilha.extend(rede.adj.get(u, ()))
print("componentes:", cid, "| LIS comp", comp_of.get(ka), "MAD comp", comp_of.get(kb))
