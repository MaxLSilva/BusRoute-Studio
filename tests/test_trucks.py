"""Testes do mercado de cargas (so biblioteca padrao: `python -m unittest`)."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from busroute import trucks as TK                                # noqa: E402
from busroute.data import DLC_ORDER, cities_for_dlcs              # noqa: E402
from busroute.truckrouter import plan_job, random_job             # noqa: E402

ALL = tuple(d for d, _ in DLC_ORDER)


class CatalogTest(unittest.TestCase):
    def test_reboques_e_cargas_coerentes(self):
        ids = [t["id"] for t in TK.TRAILERS]
        self.assertEqual(len(ids), len(set(ids)))
        for tl in TK.TRAILERS:
            self.assertTrue(TK.cargos_for(tl["id"]), tl["id"])
            self.assertGreater(tl["capacity"], 0)
            self.assertGreater(tl["rate"], 0)
        for cargo in TK.CARGOS:
            self.assertTrue(set(cargo["trailers"]) <= set(ids), cargo["name"])
            self.assertIn(cargo["cls"], TK.CLASS_LABEL)

    def test_todas_as_categorias_de_conquista_existem(self):
        seen = {c["cls"] for c in TK.CARGOS}
        self.assertTrue(set(TK.CLASS_LABEL) <= seen, TK.CLASS_LABEL.keys() - seen)

    def test_hct_so_na_finlandia_e_suecia(self):
        ok, why = TK.chain_allowed("hct", ["Finlândia", "Suécia"])
        self.assertTrue(ok, why)
        bad, why = TK.chain_allowed("hct", ["Finlândia", "Alemanha"])
        self.assertFalse(bad)
        self.assertIn("Alemanha", why)


class PlanJobTest(unittest.TestCase):
    def test_trabalho_completo(self):
        job = plan_job("lisboa", "paris", dlcs=ALL)
        self.assertEqual(job["points"][0]["id"], "lisboa")
        self.assertEqual(job["points"][-1]["id"], "paris")
        self.assertGreater(job["total_km"], 1000)
        self.assertGreater(job["revenue"], 0)
        self.assertAlmostEqual(job["profit"], round(job["revenue"] - job["costs_total"], 2), places=2)
        self.assertAlmostEqual(job["costs_total"], round(sum(job["costs"].values()), 2), places=2)
        self.assertGreater(job["slack"], 0)
        self.assertIn("->", job["title"])

    def test_relogio_nunca_recua(self):
        job = plan_job("lisboa", "stockholm", dlcs=ALL)
        last = job["depart_min"]
        for p in job["points"]:
            self.assertGreaterEqual(p["arrive_abs"], last)
            self.assertEqual(p["depart"], _clock(p["arrive_abs"] + p["dwell"]))
            last = p["arrive_abs"] + p["dwell"]

    def test_deterministico_com_seed(self):
        a = plan_job("madrid", "wien", dlcs=ALL, seed=42)
        b = plan_job("madrid", "wien", dlcs=ALL, seed=42)
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(a["revenue"], b["revenue"])
        self.assertEqual(a["slack"], b["slack"])

    def test_peso_acima_da_capacidade_e_baixado(self):
        job = plan_job("porto", "sevilla", dlcs=ALL, mass_t=99.0)
        self.assertLessEqual(job["mass_t"], job["capacity_t"])
        self.assertTrue(any("capacidade" in t for _lvl, t in job["warnings"]))

    def test_carga_trocada_passa_para_o_reboque(self):
        job = plan_job("porto", "sevilla", dlcs=ALL, trailer_id="refrigerated",
                       cargo_name="Vigas de aco")
        self.assertIn("refrigerated", job["cargo"]["trailers"])

    def test_hct_fora_da_lei_avisa(self):
        job = plan_job("lisboa", "berlin", dlcs=ALL, chain="hct")
        self.assertTrue(any(lvl == "bad" for lvl, _t in job["warnings"]))

    def test_urgente_tem_folga_curta(self):
        normal = plan_job("madrid", "wien", dlcs=ALL, seed=3)
        urgente = plan_job("madrid", "wien", dlcs=ALL, seed=3, urgent=True)
        self.assertLess(urgente["slack"], normal["slack"])
        self.assertGreater(urgente["revenue"], normal["revenue"])

    def test_conquistas_por_distancia(self):
        longo = plan_job("lisboa", "helsinki", dlcs=ALL)
        chaves = {h["key"] for h in longo["hits"]}
        self.assertIn("job_2000_km", chaves)
        curto = plan_job("lisboa", "porto", dlcs=ALL)
        self.assertNotIn("job_2000_km", {h["key"] for h in curto["hits"]})

    def test_recusas(self):
        with self.assertRaises(ValueError):
            plan_job("lisboa", "lisboa", dlcs=ALL)
        with self.assertRaises(ValueError):
            plan_job("lisboa", "atlantida", dlcs=ALL)
        with self.assertRaises(ValueError):
            plan_job("lisboa", "paris", dlcs=("base",))

    def test_conquistas_pertencem_ao_catalogo(self):
        from busroute import achievements as ACH
        for job in (plan_job("lisboa", "helsinki", dlcs=ALL),
                    plan_job("wien", "madrid", dlcs=ALL, urgent=True, trailer_id="fuel_tank")):
            for hit in job["hits"]:
                self.assertIn(hit["key"], ACH.BY_KEY)
                self.assertTrue(hit["reason"])

    def test_todos_os_reboques_dao_lucro(self):
        for tl in TK.TRAILERS:
            cargo = TK.cargos_for(tl["id"])[0]
            job = plan_job("lisboa", "madrid", dlcs=ALL, trailer_id=tl["id"],
                           cargo_name=cargo["name"], seed=7)
            self.assertGreater(job["profit"], 0, tl["id"])
            self.assertLessEqual(job["mass_t"], job["capacity_t"] + 0.01)
            self.assertGreater(job["arrive_min"], job["depart_min"])

    def test_random_job_dentro_do_mercado(self):
        for seed in range(6):
            job = random_job(dlcs=ALL, seed=seed)
            self.assertGreaterEqual(job["total_km"], 200)
            self.assertLessEqual(job["total_km"], 2600)
            self.assertIn(job["trailer"]["id"], [t["id"] for t in TK.TRAILERS])


def _clock(minutes):
    minutes = int(minutes) % (24 * 60)
    return "%02d:%02d" % (minutes // 60, minutes % 60)


if __name__ == "__main__":
    unittest.main()
