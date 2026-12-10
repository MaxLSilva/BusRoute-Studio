"""Carreira, edicoes/acessorios e atalhos das conquistas de camiao."""
import json
import os
import tempfile
import unittest

from busroute import achievements as ACH
from busroute import trucks as TK
from busroute.career import Career
from busroute.truckrouter import plan_job


def _job(**kw):
    base = dict(truck_id="scania_r", trailer_id="curtainsider", cargo_name="Paletes de mercearia",
                mass_t=20.0, dlcs=("base", "east", "france", "iberia"), depart="08:00")
    base.update(kw)
    return plan_job("lisboa", "paris", **base)


class CareerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "career.json")
        self.career = Career(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_career(self):
        s = self.career.summary()
        self.assertEqual(s["jobs"], 0)
        self.assertEqual(s["companies"], 0)
        self.assertEqual(s["streak"], 0)
        self.assertFalse(os.path.exists(self.path))     # nao escreve sem trabalho

    def test_record_persists_and_counts_news(self):
        job = _job()
        news = self.career.record(job)
        self.assertTrue(news["company"])
        self.assertTrue(news["cargo"])
        reloaded = Career(self.path).summary()
        self.assertEqual(reloaded["jobs"], 1)
        self.assertEqual(reloaded["companies"], 1)
        self.assertEqual(reloaded["km"], round(job["total_km"], 1))
        self.assertEqual(reloaded["profit"], round(job["profit"], 2))
        self.assertEqual(reloaded["streak"], 1)
        again = Career(self.path).record(job)
        self.assertFalse(again["company"])          # mesma companhia: nada novo

    def test_bonus_grows_with_companies(self):
        self.assertEqual(self.career.company_reward("BCP", 1000.0), 0.0)
        shippers = list(TK.SHIPPERS)[:4]
        for shipper in shippers:
            self.career.record(dict(_job(), shipper=shipper))
        reward = self.career.company_reward("BCP", 1000.0)
        known = len(shippers)
        self.assertAlmostEqual(reward, 1000.0 * known * TK.COMPANY_BONUS, places=2)

    def test_corrupt_file_starts_clean(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("{isto nao e json")
        fresh = Career(self.path)
        self.assertEqual(fresh.summary()["jobs"], 0)
        fresh.record(_job())
        with open(self.path, encoding="utf-8") as fh:
            self.assertIn("jobs", json.load(fh))

    def test_reset(self):
        self.career.record(_job())
        self.career.reset()
        self.assertEqual(Career(self.path).summary()["jobs"], 0)

    def test_plan_uses_career_bonus(self):
        for shipper in list(TK.SHIPPERS)[:5]:
            self.career.record(dict(_job(), shipper=shipper))
        plain = _job()
        with_bonus = _job(career=self.career)
        self.assertEqual(plain["company_bonus"], 0.0)
        self.assertGreater(with_bonus["company_bonus"], 0.0)
        self.assertAlmostEqual(with_bonus["revenue"], plain["revenue"] + with_bonus["company_bonus"], 2)


class EditionTests(unittest.TestCase):
    def test_editions_only_for_162_models(self):
        for tid in TK.EDITION_MODELS:
            self.assertIn("emerald", TK.editions_for(tid))
        others = [t["id"] for t in TK.TRUCKS if t["id"] not in TK.EDITION_MODELS]
        for tid in others:
            self.assertEqual(TK.editions_for(tid), ["standard"])

    def test_surcharge(self):
        base = TK.price_of("daf_xg", "standard")
        self.assertAlmostEqual(TK.price_of("daf_xg", "emerald"), base * 1.075, places=0)
        self.assertAlmostEqual(TK.price_of("daf_xg", "czech30"), base * 1.09, places=0)
        # edicao invalida para o modelo nao inventa preco
        self.assertEqual(TK.price_of("scania_r", "emerald"), TK.price_of("scania_r", "standard"))

    def test_accessories_sum(self):
        got = TK.accessories_for(["bullbar", "strobe", "nao_existe"])
        self.assertAlmostEqual(got, 1250 + 780)
        self.assertEqual(TK.accessories_for([]), 0)

    def test_plan_clamps_unknown_edition(self):
        job = _job(truck_id="scania_r", edition="emerald")
        self.assertEqual(job["edition"], "standard")
        self.assertIn("edition", job)
        self.assertEqual(job["edition_label"], TK.EDITION_LABEL["standard"])
        self.assertEqual(job["accessories"], [])
        self.assertFalse(job["governor"])

    def test_plan_keeps_valid_edition(self):
        job = _job(truck_id="daf_xg", edition="sapphire")
        self.assertEqual(job["edition"], "sapphire")
        self.assertGreater(job["truck_price"], TK.price_of("daf_xg", "standard"))


class TruckAchievementHintTests(unittest.TestCase):
    def test_every_truck_key_exists_in_catalog(self):
        from ui.truckach import TRUCK_GROUPS
        for key, row in ACH.BY_KEY.items():
            if row["g"] in TRUCK_GROUPS:
                self.assertIn(key, ACH.BY_KEY)
                self.assertTrue(row["n"])

    def test_job_plan_hint(self):
        from ui.truckach import job_plan_hint, is_truck_row
        self.assertEqual(job_plan_hint(ACH.BY_KEY["st_silo"]), {"job_type": "special"})
        self.assertEqual(job_plan_hint(ACH.BY_KEY["hc_firstjob"]), {"job_type": "heavy"})
        no_ferry = job_plan_hint(ACH.BY_KEY["job_no_ferry"])
        self.assertEqual(no_ferry["min_km"], 2200)
        self.assertIn(no_ferry["job_type"], TK.JOB_TYPE_LABEL)
        self.assertTrue(is_truck_row(ACH.BY_KEY["hc_allcargos"]))
        self.assertFalse(is_truck_row(ACH.BY_KEY["map_discover_60"]))

    def test_catalog_plan_rows_use_real_keys(self):
        from ui.truckach import catalog_plan_rows
        rows = catalog_plan_rows()
        self.assertGreaterEqual(len(rows), 8)
        for row in rows:
            self.assertIn(row["key"], ACH.BY_KEY)


if __name__ == "__main__":
    unittest.main()
