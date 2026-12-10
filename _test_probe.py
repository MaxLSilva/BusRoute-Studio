import time
from busroute import gamemap

cache = gamemap.TileCache(workers=8)
z = 9
alvo = (-8.60, 39.0)   # Santarem-ish, deve ter rodovia
for x in (243, 244, 245):
    for y in (194, 195, 196, 197):
        t0 = time.time()
        g = cache.get(z, x, y)
        while g is None and time.time() - t0 < 20:
            cache.request(z, x, y); time.sleep(0.25)
            g = cache.get(z, x, y)
        if not g:
            print(x, y, "sem dados"); continue
        e, _, _ = gamemap.collect((g,))
        if not e:
            print(x, y, "vazio"); continue
        lons = [p[0] for _, aneis in e for a in aneis for p in a]
        lats = [p[1] for _, aneis in e for a in aneis for p in a]
        tem = min(lons) <= alvo[0] <= max(lons) and min(lats) <= alvo[1] <= max(lats)
        print("tile %d,%d: lon %.3f..%.3f lat %.3f..%.3f aneis=%d %s" %
              (x, y, min(lons), max(lons), min(lats), max(lats), len(e), "<< contem alvo" if tem else ""))
cache.stop()
