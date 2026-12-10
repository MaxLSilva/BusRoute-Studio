import time
from busroute import gamemap, roadnet

LIS = (-9.14, 38.72); MAD = (-3.70, 40.42)
z = 9
caixa = gamemap.tiles_for(-9.3, -3.6, 38.6, 40.5, z)
print("z9 tiles:", len(caixa))
cache = gamemap.TileCache(workers=8)
geoms = []
t00 = time.time()
for (x, y) in caixa:
    g = cache.get(z, x, y)
    while g is None and time.time() - t00 < 60:
        cache.request(z, x, y); time.sleep(0.3)
        g = cache.get(z, x, y)
    geoms.append(g)
print("tiles prontos em %.1fs" % (time.time() - t00))
t0 = time.time()
rede = roadnet.construir(geoms)
print("grafo: %d nos em %.1fs" % (rede.total_nos(), time.time()-t0))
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
print("componentes:", cid)
ka = rede.aproximar(*LIS); kb = rede.aproximar(*MAD)
t0 = time.time()
linha = roadnet.traco_na_estrada(rede, [LIS, MAD])
print("caminho %.1fs -> pts=%s" % (time.time()-t0, len(linha) if linha else None))
if linha and len(linha) > 2:
    km = sum(roadnet.km_entre(a[0],a[1],b[0],b[1]) for a,b in zip(linha, linha[1:]))
    print("km via real: %.0f" % km)
cache.stop()
