import collections, math
from busroute import gamemap, roadnet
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
ativos = []
for lon1, lat1, lon2, lat2, fator in brutos:
    ka, kb = roadnet._chave(lon1, lat1), roadnet._chave(lon2, lat2)
    if ka == kb: continue
    peso = roadnet.km_entre(lon1, lat1, lon2, lat2) * fator
    ativos.append([ka, kb, peso])
    rede.nos.setdefault(ka, (lon1, lat1))
    rede.nos.setdefault(kb, (lon2, lat2))
n1 = rede._soldar(ativos)
print("soldas r1:", n1)
grau = collections.Counter()
for s in ativos:
    grau[s[0]] += 1; grau[s[1]] += 1
pontas = [k for k, gg in grau.items() if gg == 1]
print("pontas restantes:", len(pontas))
# para 3 pontas, reproduz a busca e mostra porque falha
passo = 0.02
indice = {}
for i, s in enumerate(ativos):
    for k2 in (s[0], s[1]):
        lon, lat = rede.nos[k2]
        indice.setdefault((math.floor(lon/passo), math.floor(lat/passo)), []).append(i)
alcance = max(1, int(math.ceil(0.50 / 1.11 / passo)) + 1)
for k in pontas[:3]:
    lon, lat = rede.nos[k]
    bx, by = math.floor(lon/passo), math.floor(lat/passo)
    candis = 0; melhor = (9e9, None)
    porque = []
    for dx in range(-alcance, alcance+1):
        for dy in range(-alcance, alcance+1):
            for i in indice.get((bx+dx, by+dy), ()):
                s = ativos[i]
                if s[0] == k or s[1] == k:
                    continue
                candis += 1
                d, t, px, py = roadnet._ponto_segmento(lon, lat, *(rede.nos[s[0]] + rede.nos[s[1]]))
                if d < melhor[0]: melhor = (d, (i, t, px, py))
    print("ponta", k, "candis proprios=%d melhor=%.3f km kj_igual=%s" %
          (candis, melhor[0], melhor[1] and roadnet._chave(melhor[1][2], melhor[1][3]) == k))
