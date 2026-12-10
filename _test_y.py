import math, time
from busroute import gamemap

z = 9
n = 2.0 ** z
def lat_top(y):
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
cache = gamemap.TileCache(workers=8)
x0, y0 = 243, 196
g = cache.get(z, x0, y0)
t0 = time.time()
while g is None and time.time() - t0 < 25:
    cache.request(z, x0, y0); time.sleep(0.3)
    g = cache.get(z, x0, y0)
e, _, _ = gamemap.collect((g,))
lats = [p[1] for _, aneis in e for a in aneis for p in a]
lons = [p[0] for _, aneis in e for a in aneis for p in a]
print("nominal lon %.4f..%.4f lat %.4f..%.4f" %
      (-180+360*x0/n, -180+360*(x0+1)/n, lat_top(y0+1), lat_top(y0)))
print("dados    lon %.4f..%.4f lat %.4f..%.4f" % (min(lons), max(lons), min(lats), max(lats)))
cache.stop()
