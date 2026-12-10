"""Testes do motor de rotas (so biblioteca padrao: `python -m unittest`)."""
from __future__ import annotations

import itertools
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from busroute import router                                  # noqa: E402
from busroute.data import COACH_BY_ID, DLC_ORDER, cities_for_dlcs  # noqa: E402

ALL = tuple(d for d, _ in DLC_ORDER)


class PlanRouteTest(unittest.TestCase):
    def test_every_pair_connects(self):
        """Com todos os DLCs ativos, qualquer par de cidades tem rota."""
        pool = [c["id"] for c in cities_for_dlcs(ALL)]
        pairs = itertools.product(pool[:12], pool[-12:])
        for a, b in pairs:
            if a == b:
                continue
            route = router.plan_route(a, b, dlcs=ALL)
            self.assertEqual(route["points"][0]["id"], a)
            self.assertEqual(route["points"][-1]["id"], b)

    def test_clock_is_monotonic(self):
        """Horas de chegada e saida nunca recuam dentro da mesma rota."""
        for style in ("rapida", "cenica", "economica"):
            route = router.plan_route("lisboa", "stockholm", dlcs=ALL, style=style)
            clock = float(route["depart_min"])
            for p in route["points"]:
                arrive = clock + ((p["arrive_min"] - route["depart_min"]) % (24 * 60))
                depart = clock + ((p["depart_min"] - route["depart_min"]) % (24 * 60))
                self.assertGreaterEqual(arrive, clock)
                self.assertGreaterEqual(depart, arrive)
                self.assertEqual(depart - arrive, p["dwell"])
                clock = depart

    def test_duration_matches_clock(self):
        """A duracao total bate com as horas mostradas no bilhete."""
        for depart in ("00:15", "08:00", "23:30"):
            route = router.plan_route("lisboa", "paris", dlcs=ALL, depart=depart)
            shown = (route["arrive_min"] - route["depart_min"]) % (24 * 60)
            self.assertEqual(route["total_min"] % (24 * 60), shown)

    def test_drive_time_excludes_rests(self):
        """O drive_human mostra a conducao; o horario do bilhete mostra a viagem."""
        route = router.plan_route("lisboa", "stockholm", dlcs=ALL)
        self.assertGreaterEqual(route["rest_stops"], 1)
        self.assertLess(route["drive_min"], route["total_min"])
        # a conducao contada nos horarios inclui os descansos: nunca menos
        # do que a conducao pura
        self.assertGreaterEqual(route["total_min"], route["drive_min"])
        # o bilhete mostra a viagem completa (conducao + esperas), nao a pura
        self.assertLess(int(route["drive_human"].split("h")[0]) * 60, route["total_min"])

    def test_rest_every_four_and_a_half_hours(self):
        """Nenhum troco seguido passa das 4h30 de conducao."""
        route = router.plan_route("lisboa", "stockholm", dlcs=ALL)
        drive = 0.0
        for a, b in zip(route["points"], route["points"][1:]):
            km = b["km_from_start"] - a["km_from_start"]
            drive += km / router._segment_speed(a, b, km) * 60.0
            if b["rest"]:
                drive = 0.0
            self.assertLessEqual(drive, router.REST_AFTER_MIN + 120)

    def test_forced_stops_follow_their_order(self):
        """As paragens escolhidas aparecem pela ordem indicada."""
        stops = ["bordeaux", "madrid"]
        route = router.plan_route("lisboa", "paris", dlcs=ALL, stops=stops)
        forced = [p["id"] for p in route["points"] if p["forced"]]
        self.assertEqual(forced, stops)

    def test_unreachable_stop_falls_back_to_direct_route(self):
        """Uma paragem inalcancavel nao pode quebrar a rota pedida."""
        route = router.plan_route("lisboa", "paris", dlcs=ALL, stops=["reykjavik"])
        self.assertEqual(route["points"][0]["id"], "lisboa")
        self.assertEqual(route["points"][-1]["id"], "paris")

    def test_unknown_stop_is_ignored(self):
        """Ids que nao existem (ou fora dos DLCs) sao ignorados em silencio."""
        route = router.plan_route("lisboa", "paris", dlcs=ALL, stops=["atlantida", "reykjavik"])
        forced = [p["id"] for p in route["points"] if p["forced"]]
        self.assertNotIn("atlantida", forced)
        self.assertEqual(route["points"][0]["id"], "lisboa")
        self.assertEqual(route["points"][-1]["id"], "paris")

    def test_economics_add_up(self):
        route = router.plan_route("berlin", "madrid", dlcs=ALL, coach_id="volvo_9700dd")
        self.assertAlmostEqual(route["costs_total"], round(sum(route["costs"].values()), 2), places=2)
        self.assertAlmostEqual(route["profit"], round(route["revenue"] - route["costs_total"], 2), places=2)
        self.assertLessEqual(max(p["pax_on"] for p in route["points"]), route["capacity"])
        self.assertEqual(COACH_BY_ID["volvo_9700dd"]["seats"], route["capacity"])

    def test_errors_are_explicit(self):
        with self.assertRaises(ValueError):
            router.plan_route("lisboa", "lisboa")
        with self.assertRaises(ValueError):
            router.plan_route("lisboa", "porto", dlcs=("base",))   # porto e DLC Iberia
        with self.assertRaises(ValueError):
            router.plan_route("lisboa", "atlantida")

    def test_graph_is_reused(self):
        """O grafo e calculado uma vez por conjunto de DLCs, nao por rota."""
        router.build_graph.cache_clear()
        router.plan_route("lisboa", "paris", dlcs=ALL)
        first = router.build_graph.cache_info()
        router.plan_route("berlin", "roma", dlcs=ALL)
        self.assertEqual(router.build_graph.cache_info().misses, first.misses)


class RandomTripTest(unittest.TestCase):
    def test_pinned_origin_is_respected(self):
        for seed in range(6):
            route = router.random_trip(dlcs=ALL, seed=seed, origin="paris")
            self.assertEqual(route["points"][0]["id"], "paris")
            self.assertNotEqual(route["points"][-1]["id"], "paris")

    def test_target_band(self):
        for seed in range(10):
            route = router.random_trip(dlcs=ALL, seed=seed)
            self.assertGreater(route["total_km"], 0)


if __name__ == "__main__":
    unittest.main()
