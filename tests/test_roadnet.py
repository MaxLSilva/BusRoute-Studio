# -*- coding: utf-8 -*-
"""Grafo de estradas reais (HaulMP): montagem, aproximacao e caminho."""
import math
import unittest

from busroute import roadnet


def _geoms_grade(n=6, passo=0.02):
    """Rede sintetica: reticulado de vias que se cruzam nos nos.

    Horizontais e verticais com vertices a cada 0.01 grau e pontas
    coincidentes, tal como as vias reais partilham vertices nos cruzamentos.
    """
    geoms = []
    fim = -0.05 + (n - 1) * passo
    for i in range(n):
        t = i * passo
        horizontal = [(-0.05 + j * 0.01, t) for j in range(int((fim + 0.05) / 0.01) + 1)]
        vertical = [(t, -0.05 + j * 0.01) for j in range(int((fim + 0.05) / 0.01) + 1)]
        geoms.append({"props": {"type": "road", "roadType": "freeway"},
                      "rings": [horizontal]})
        geoms.append({"props": {"type": "road", "roadType": "divided"},
                      "rings": [vertical]})
    return geoms


class TestRede(unittest.TestCase):
    def test_construir_e_aproximar(self):
        rede = roadnet.construir([_geoms_grade()])
        self.assertGreater(rede.total_nos(), 10)
        k = rede.aproximar(0.005, 0.003)          # a meio do cruzamento
        self.assertIsNotNone(k)
        lon, lat = rede.nos[k]
        self.assertLess(abs(lon), 0.03)
        self.assertLess(abs(lat), 0.03)
        self.assertIsNone(rede.aproximar(3.0, 3.0, raio=0.4))   # longe de tudo

    def test_caminho_segue_a_estrada(self):
        rede = roadnet.construir([_geoms_grade(12, 0.03)])
        a = rede.aproximar(-0.048, 0.0)
        b = rede.aproximar(0.0, 0.063)
        self.assertIsNotNone(a)
        self.assertIsNotNone(b)
        trilha = rede.caminho(a, b)
        self.assertIsNotNone(trilha)
        pts = [rede.nos[k] for k in trilha]
        # nenhum salto do caminho ultrapassa a diagonal de uma celula da grade
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            self.assertLess(roadnet.km_entre(x1, y1, x2, y2), 8.0)
        # o caminho nao anda para longe do destino
        d0 = roadnet.km_entre(-0.048, 0.0, 0.0, 0.063)
        total = sum(roadnet.km_entre(x1, y1, x2, y2)
                    for (x1, y1), (x2, y2) in zip(pts, pts[1:]))
        self.assertLess(total, d0 * 2.5)

    def test_traco_na_estrada_liga_varios_pontos(self):
        rede = roadnet.construir([_geoms_grade(12, 0.03)])
        pontos = [(-0.045, -0.02), (0.015, -0.01), (0.06, 0.045)]
        linha = roadnet.traco_na_estrada(rede, pontos)
        self.assertIsNotNone(linha)
        self.assertGreaterEqual(len(linha), len(pontos))
        # cada waypoint fica "colado" a um no do grafo
        for wx, wy in pontos:
            d = min(roadnet.km_entre(wx, wy, lx, ly) for lx, ly in linha)
            self.assertLess(d, 6.0)

    def test_traco_sem_estrada_perto_devolve_none(self):
        rede = roadnet.construir([_geoms_grade(4, 0.02)])
        self.assertIsNone(roadnet.traco_na_estrada(rede, [(9.0, 9.0), (9.1, 9.1)]))


if __name__ == "__main__":
    unittest.main()
