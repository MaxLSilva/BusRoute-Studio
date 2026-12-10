import math
from busroute import gamemap, roadnet, vectortile

cache = gamemap.TileCache(workers=8)
z = 9
# dois tiles vizinhos horizontais perto de Lisboa
x0, y0 = vectortile.lonlat_to_tile(-9.14, 38.72, z)
print("tile base:", x0, y0)
gA = cache.get(z, x0, y0)
gB = cache.get(z, x0 + 1, y0)
if gA is None: cache.request(z, x0, y0)
if gB is None: cache.request(z, x0 + 1, y0)
import time
for _ in range(60):
    gA = cache.get(z, x0, y0); gB = cache.get(z, x0 + 1, y0)
    if gA and gB: break
    time.sleep(0.3)
eA, _, _ = gamemap.collect((gA,))
eB, _, _ = gamemap.collect((gB,))
n = 2.0 ** z; borda = -180.0 + 360.0 * (x0 + 1) / n  # lon da fronteira
print("fronteira lon:", borda)
pA = []
for cls, aneis in eA:
    for a in aneis:
        if abs(a[-1][0] - borda) < 0.02:
            pA.append(a[-1])
pB = []
for cls, aneis in eB:
    for a in aneis:
        if abs(a[0][0] - borda) < 0.02:
            pB.append(a[0])
print("pontas em A na borda: %d | em B: %d" % (len(pA), len(pB)))
melhores = []
for p in pA[:60]:
    d = min((roadnet.km_entre(p[0], p[1], q[0], q[1]), q) for q in pB) if pB else None
    if d: melhores.append(d[0])
melhores.sort()
print("menores vaos A->B (km):", [round(d, 4) for d in melhores[:12]])
cache.stop()
