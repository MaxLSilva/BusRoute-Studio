import math, time
from busroute import gamemap, roadnet

cache = gamemap.TileCache(workers=8)
z = 9
caixa = gamemap.tiles_for(-9.3, -3.6, 38.6, 40.5, z)
geoms = []
none_count = 0
for (x, y) in caixa:
    g = cache.get(z, x, y)
    if g is None:
        none_count += 1
    geoms.append(g)
print("tiles sem dados:", none_count, "de", len(caixa))
estradas, _, cities = gamemap.collect(tuple(g for g in geoms if g))
print("aneis:", len(estradas), "por classe:",
      {c: sum(1 for cc, a in estradas if cc == c) for c in ("freeway","divided","local")})
# comprimento total e espacamento de vertices
tot = 0.0; npontos = 0
for cls, aneis in estradas:
    for a in aneis:
        npontos += len(a)
        for p, q in zip(a, a[1:]):
            tot += roadnet.km_entre(p[0], p[1], q[0], q[1])
print("pontos=%d comprimento total=%.0f km (medio %.0f m por segmento)" % (npontos, tot, tot/max(1,npontos-1)))
# gaps entre pontas de aneis
pontas = []
for cls, aneis in estradas:
    for a in aneis:
        pontas.append(a[0]); pontas.append(a[-1])
gaps_proximos = 0
for i, p in enumerate(pontas):
    for q in pontas[i+1:i+400]:
        d = roadnet.km_entre(p[0], p[1], q[0], q[1])
        if d < 0.2:
            gaps_proximos += 1
            break
print("pontas=%d com par <200m: %d" % (len(pontas), gaps_proximos))
cache.stop()
