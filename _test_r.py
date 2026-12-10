import collections
from busroute import gamemap, roadnet
LIS = (-9.14, 38.72); MAD = (-3.70, 40.42)
cache = gamemap.TileCache(workers=8)
z = 9
caixa = gamemap.tiles_for(-9.3, -3.6, 38.6, 40.5, z)
geoms = [cache.get(z, x, y) for (x, y) in caixa]
cache.stop()
brutos = []
for g in geoms:
    if not g: continue
    e, _, _ = gamemap.collect((g,))
    for cls, aneis in e:
        fator = roadnet.PENALIZACAO_LOCAL if cls == "local" else 1.0
        for anel in aneis:
            for (l1, la1), (l2, la2) in zip(anel, anel[1:]):
                brutos.append((l1, la1, l2, la2, fator))
rede = roadnet.RedeEstradas()
# montar passo a passo
import busroute.roadnet as rn
orig_soldar = rn.RedeEstradas._soldar
def soldar_log(self, ativos):
    n = orig_soldar(self, ativos)
    grau = collections.Counter()
    for s in ativos:
        grau[s[0]] += 1; grau[s[1]] += 1
    pontas = sum(1 for g in grau.values() if g == 1)
    print("  soldar: +%-5d pontas restantes=%d nos=%d" % (n, pontas, len(self.nos)))
    return n
rn.RedeEstradas._soldar = soldar_log
soldas = rede.montar(brutos)
print("total soldas", soldas)
ka = rede.aproximar(*LIS); kb = rede.aproximar(*MAD)
trilha = rede.caminho(ka, kb) if ka and kb else None
print("caminho:", len(trilha) if trilha else None)
