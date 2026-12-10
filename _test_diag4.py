from busroute import gamemap, roadnet
LIS = (-9.14, 38.72); MAD = (-3.70, 40.42)
cache = gamemap.TileCache(workers=8)
z = 9
caixa = gamemap.tiles_for(-9.3, -3.6, 38.6, 40.5, z)
geoms = [cache.get(z, x, y) for (x, y) in caixa]
cache.stop()
rede = roadnet.construir(geoms)
comp_of = {}
comps = {}
for k in rede.nos:
    # descobrir comp por BFS preguiçoso
    pass
cid = 0
caixas = {}
vistos = set()
for k in rede.nos:
    if k in vistos: continue
    cid += 1
    pilha = [k]; n = 0
    lo = hi = None; la = lb = None
    while pilha:
        u = pilha.pop()
        if u in vistos: continue
        vistos.add(u); n += 1
        lon, lat = rede.nos[u]
        lo = lon if lo is None else min(lo, lon); hi = lon if hi is None else max(hi, lon)
        la = lat if la is None else min(la, lat); lb = lat if lb is None else max(lb, lat)
        pilha.extend(rede.adj.get(u, ()))
    caixas[cid] = (n, lo, hi, la, lb)
maiores = sorted(caixas.items(), key=lambda kv: -kv[1][0])[:8]
for cid, (n, lo, hi, la, lb) in maiores:
    print("comp %d: %d nos  lon %.2f..%.2f  lat %.2f..%.2f" % (cid, n, lo, hi, la, lb))
# onde fica LIS e MAD
ka = rede.aproximar(*LIS); kb = rede.aproximar(*MAD)
comp_of = {}
for c, (n, *_r) in caixas.items():
    pass
# recomputa comp de ka/kb
def comp_de(k):
    pilha = [k]; v = set()
    while pilha:
        u = pilha.pop()
        if u in v: continue
        v.add(u)
        pilha.extend(rede.adj.get(u, ()))
    return len(v)
print("LIS comp tamanho:", comp_de(ka), "MAD comp tamanho:", comp_de(kb))
