
# Sem rede nos testes: o guard desliga o TileCache do HaulMP na AppWindow.
import os as _os
_os.environ.setdefault("BRS_SEM_REDE", "1")

import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import unittest
from ui import appwindow as aw


class SettingsSanitizerTests(unittest.TestCase):
    def test_wrong_types_fall_back(self):
        out = aw.AppWindow._sanitize_settings({
            "pax": "muitos", "coach": 12345, "dlcs": "nao-e-lista",
            "style": None, "stops": {"a": 1}, "origin": 99,
            "truck_mass": "pesado", "truck_stops": "x", "night": "sim",
        })
        self.assertEqual(out["pax"], aw.DEFAULTS["pax"])
        self.assertEqual(out["coach"], aw.DEFAULTS["coach"])
        self.assertEqual(out["dlcs"], aw.DEFAULTS["dlcs"])
        self.assertEqual(out["style"], aw.DEFAULTS["style"])
        self.assertEqual(out["origin"], aw.DEFAULTS["origin"])
        self.assertEqual(out["truck_mass"], aw.DEFAULTS["truck_mass"])
        self.assertEqual(out["truck_stops"], [])
        self.assertFalse(out["night"])

    def test_good_values_kept(self):
        src = dict(aw.DEFAULTS)
        src.update({"pax": 55, "style": "cenica", "truck_mass": 30.5, "night": True,
                    "dlcs": ["base", "iberia"], "truck_stops": ["porto"]})
        out = aw.AppWindow._sanitize_settings(src)
        self.assertEqual(out["pax"], 55)
        self.assertEqual(out["style"], "cenica")
        self.assertAlmostEqual(out["truck_mass"], 30.5)
        self.assertTrue(out["night"])
        self.assertEqual(out["dlcs"], ["base", "iberia"])
        self.assertEqual(out["truck_stops"], ["porto"])

    def test_unknown_dlc_and_city_dropped(self):
        out = aw.AppWindow._sanitize_settings({"dlcs": ["base", "atlantida"], "origin": "atlantida"})
        self.assertEqual(out["dlcs"], ["base"])
        self.assertEqual(out["origin"], aw.DEFAULTS["origin"])

    def test_empty_dlc_list_restores_defaults(self):
        out = aw.AppWindow._sanitize_settings({"dlcs": []})
        self.assertEqual(out["dlcs"], aw.DEFAULTS["dlcs"])

    def test_pax_out_of_range_clamped_to_default(self):
        self.assertEqual(aw.AppWindow._sanitize_settings({"pax": 0})["pax"], 100)
        self.assertEqual(aw.AppWindow._sanitize_settings({"pax": 900})["pax"], 100)


if __name__ == "__main__":
    unittest.main()
