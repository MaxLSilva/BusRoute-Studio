import collections
from busroute import gamemap, roadnet

LIS = (-9.14, 38.72); MAD = (-3.70, 40.42)
cache = gamemap.TileCache(workers=8)
z = 9
caixa = gamemap.tiles_for(-9.3, -3.6, 38.6, 40.5, z)
geoms = [cache.get(z, x, y) for (x, y) in caixa]
cache.stop()
rede = roadnet.construir(geoms)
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
tamanhos = collections.Counter(comp_of.values())
print("componentes:", cid)
print("10 maiores:", tamanhos.most_common(10))
ka = rede.aproximar(*LIS); kb = rede.aproximar(*MAD)
print("LIS -> comp", comp_of.get(ka), "| MAD -> comp", comp_of.get(kb))
