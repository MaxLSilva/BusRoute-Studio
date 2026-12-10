import time
from busroute import gamemap, roadnet

LIS = (-9.14, 38.72); MAD = (-3.70, 40.42)
cache = gamemap.TileCache(workers=6)
for z in (6, 7, 8):
    caixa = gamemap.tiles_for(-9.3, -3.6, 38.6, 40.5, z)
    geoms = []
    for (x, y) in caixa:
        g = cache.get(z, x, y)
        t0 = time.time()
        while g is None and time.time() - t0 < 30:
            cache.request(z, x, y); time.sleep(0.3)
            g = cache.get(z, x, y)
        geoms.append(g)
    t0 = time.time()
    rede = roadnet.construir(geoms)
    t_grafo = time.time() - t0
    vistos = set(); comp = 0; maior = 0
    for k in rede.nos:
        if k in vistos: continue
        comp += 1
        pilha = [k]; n = 0
        while pilha:
            u = pilha.pop()
            if u in vistos: continue
            vistos.add(u); n += 1
            pilha.extend(rede.adj.get(u, ()))
        maior = max(maior, n)
    t0 = time.time()
    linha = roadnet.traco_na_estrada(rede, [LIS, MAD])
    t_path = time.time() - t0
    km = sum(roadnet.km_entre(a[0],a[1],b[0],b[1]) for a,b in zip(linha, linha[1:])) if linha else -1
    print("z=%d tiles=%d nos=%d comp=%d maior=%d | grafo %.1fs caminho %.1fs -> pts=%s km=%.0f" %
          (z, len(caixa), rede.total_nos(), comp, maior, t_grafo, t_path,
           (len(linha) if linha else None), km))
cache.stop()
