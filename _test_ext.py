import time
from busroute import gamemap

z = 9
y0 = 196
cache = gamemap.TileCache(workers=8)
for x0 in range(242, 247):
    t0 = time.time()
    g = cache.get(z, x0, y0)
    while g is None and time.time() - t0 < 25:
        cache.request(z, x0, y0); time.sleep(0.3)
        g = cache.get(z, x0, y0)
    if not g:
        print(x0, "sem dados"); continue
    estradas, _, cities = gamemap.collect((g,))
    lons = [p[0] for _, aneis in estradas for a in aneis for p in a]
    lats = [p[1] for _, aneis in estradas for a in aneis for p in a]
    n = 2.0 ** z
    print("tile x=%d nominal lon %.4f..%.4f | dados lon %.4f..%.4f (%d aneis)" %
          (x0, -180 + 360*x0/n, -180 + 360*(x0+1)/n, min(lons), max(lons), len(estradas)))
cache.stop()
