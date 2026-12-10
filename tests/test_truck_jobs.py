"""Testes da aba de cargas e rotas de camiao (mercado, tipos e avisos)."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from busroute import achievements as ACH
from busroute import trucks as TK
from busroute.data import DLC_ORDER, cities_for_dlcs
from busroute.truckrouter import plan_job, random_job

ALL = tuple(d for d, _ in DLC_ORDER)


class CatalogJobTest(unittest.TestCase):
    def test_reboque_especial_existe_e_aceita_as_17_cargas(self):
        self.assertIn("special_low", TK.TRAILER_BY_ID)
        self.assertEqual(len(TK.cargos_for_job("special")), 17)
        self.assertTrue(all(c["oversize"] for c in TK.cargos_for_job("special")))

    def test_onze_cargas_pesadas_reais(self):
        pesadas = TK.cargos_for_job("heavy")
        self.assertEqual(len(pesadas), 11)
        self.assertIn("Asphalt Miller", [c["name"] for c in pesadas])
        self.assertIn(61.0, [c["t"] for c in pesadas])

    def test_tipos_de_trabalho_tem_economia(self):
        for key, _label, _note in TK.JOB_TYPES:
            self.assertIn(key, TK.JOB_ECON)
            self.assertIn(key, TK.JOB_TYPE_LABEL)
        self.assertTrue(TK.job_needs_own_truck("freight"))
        self.assertFalse(TK.job_needs_own_truck("quick"))
        self.assertTrue(TK.job_needs_own_trailer("cargo"))

    def test_carga_trocada_mantem_o_reboque_valido(self):
        self.assertEqual(TK.cargo_by_name("Paletes de mercearia", "refrigerated")["cls"], "refrigerado")
        self.assertEqual(TK.cargo_by_name("Nao existe"), TK.CARGOS[0])


class PlanJobTypeTest(unittest.TestCase):
    def test_quick_job_nao_paga_combustivel(self):
        quick = plan_job("lisboa", "berlin", dlcs=ALL, job_type="quick", seed=5)
        freight = plan_job("lisboa", "berlin", dlcs=ALL, job_type="freight", seed=5)
        self.assertNotIn("fuel", quick["costs"])
        self.assertNotIn("tolls", quick["costs"])
        self.assertIn("fuel", freight["costs"])
        self.assertGreater(freight["revenue"], quick["revenue"])

    def test_cargo_market_paga_mais_que_freight(self):
        cargo = plan_job("wien", "madrid", dlcs=ALL, job_type="cargo", seed=9)
        freight = plan_job("wien", "madrid", dlcs=ALL, job_type="freight", seed=9)
        self.assertGreater(cargo["revenue"], freight["revenue"])
        self.assertGreater(cargo["profit"], 0)

    def test_pesadas_usam_reboque_do_dlc(self):
        job = plan_job("lisboa", "paris", dlcs=ALL, job_type="heavy",
                       cargo_name="Transformador")
        self.assertEqual(job["trailer"]["id"], "lowloader")
        self.assertEqual(job["cargo"]["name"], "Transformador")
        self.assertAlmostEqual(job["mass_t"], 45.0, places=1)
        chaves = {h["key"] for h in job["hits"]}
        self.assertIn("hc_firstjob", chaves)
        self.assertIn("hc_allcargos", chaves)

    def test_pesadas_sem_carga_escolhem_uma_do_pacote(self):
        job = plan_job("lisboa", "berlin", dlcs=ALL, job_type="heavy", seed=5)
        self.assertIn(job["trailer"]["id"], ("lowbed", "lowloader"))
        self.assertTrue(job["cargo"].get("heavy"))
        self.assertGreaterEqual(job["mass_t"], 10.0)

    def test_especial_leva_reboque_proprio_e_escolta(self):
        job = plan_job("lisboa", "paris", dlcs=ALL, job_type="special")
        self.assertEqual(job["trailer"]["id"], "special_low")
        self.assertTrue(job["cargo"]["special"])
        self.assertIn("escort", job["costs"])
        self.assertIn("st_first_cargo", {h["key"] for h in job["hits"]})
        textos = [t for _lvl, t in job["warnings"]]
        self.assertTrue(any("Dimensoes" in t for t in textos))

    def test_especial_nunca_encadeia(self):
        job = plan_job("lisboa", "paris", dlcs=ALL, job_type="special", chain="hct")
        self.assertEqual(job["chain"], "single")

    def test_paragens_intermedias_entram_na_rota(self):
        job = plan_job("lisboa", "berlin", dlcs=ALL, stops=["madrid", "paris"])
        ids = [p["id"] for p in job["points"]]
        self.assertLess(ids.index("madrid"), ids.index("paris"))
        self.assertEqual(job["stops"], ["madrid", "paris"])
        self.assertTrue(any(p.get("stop") for p in job["points"]))

    def test_paragens_invalidas_sao_ignoradas(self):
        job = plan_job("lisboa", "berlin", dlcs=ALL, stops=["lisboa", "atlantida"])
        self.assertEqual(job["stops"], [])
        self.assertEqual(job["destination"]["id"], "berlin")

    def test_tipo_desconhecido_e_recusado(self):
        with self.assertRaises(ValueError):
            plan_job("lisboa", "paris", dlcs=ALL, job_type="teleporte")


class RandomJobTypeTest(unittest.TestCase):
    def test_cada_tipo_sorteia_trabalho_valido(self):
        for jt in TK.JOB_TYPE_LABEL:
            for seed in range(3):
                job = random_job(dlcs=ALL, seed=seed, job_type=jt)
                self.assertEqual(job["job_type"], jt)
                self.assertGreater(job["profit"], 0, (jt, seed))
                self.assertIn(job["trailer"]["id"], TK.TRAILER_BY_ID)
                cargas = TK.cargos_for_job(jt, job["trailer"]["id"])
                self.assertIn(job["cargo"]["name"], [c["name"] for c in cargas])
                self.assertLessEqual(job["total_km"], 2600)

    def test_conquistas_de_carga_pesada_estao_no_catalogo(self):
        for chave in ("hc_firstjob", "hc_allcargos", "st_first_cargo", "st_silo", "hc_250t5jobs"):
            self.assertIn(chave, ACH.BY_KEY)


if __name__ == "__main__":
    unittest.main()
