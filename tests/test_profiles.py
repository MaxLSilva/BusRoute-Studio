"""Cinco perfis de viagem e o perfil direto sem paragens.

O utilizador pediu cinco perfis uteis e que uma rota direta va mesmo de uma
cidade a outra. Aqui ficam os dois lados presos: o motor (distancias, paragens
e horarios diferentes) e a interface (escolha do perfil e aviso do que muda).
"""

# Sem rede nos testes: o guard desliga o TileCache do HaulMP na AppWindow.
import os as _os
_os.environ.setdefault("BRS_SEM_REDE", "1")

import os
import tempfile
import time
import unittest

from busroute import router
from busroute.data import DLC_ORDER

ALL = [d for d, _ in DLC_ORDER]
PERFIS = ("rapida", "direta", "economica", "cenica", "conforto")


class PerfisNoMotor(unittest.TestCase):
    def _rota(self, estilo, **kw):
        return router.plan_route("lisboa", "berlin", dlcs=ALL, style=estilo, **kw)

    def test_cinco_perfis_geram_rota(self):
        vistas = set()
        for estilo in PERFIS:
            r = self._rota(estilo)
            self.assertGreater(r["total_km"], 1000, estilo)
            self.assertGreater(r["total_min"], 60, estilo)
            vistas.add((round(r["total_km"]), round(r["total_min"])))
        self.assertGreaterEqual(len(vistas), 3, "os perfis tem de se distinguir")

    def test_rota_direta_tem_so_origem_e_destino(self):
        r = self._rota("direta")
        self.assertTrue(r["direct"])
        self.assertEqual([p["name"] for p in r["points"]], ["Lisboa", "Berlin"])
        self.assertEqual(r["stops"], [])
        self.assertEqual(r["points"][0]["km_from_start"], 0)
        self.assertAlmostEqual(r["points"][-1]["km_from_start"], round(r["total_km"], 1), places=1)

    def test_direta_ignora_paragens_escolhidas(self):
        r = self._rota("direta", stops=["porto", "paris"])
        self.assertEqual(len(r["points"]), 2)
        self.assertEqual(r["stops"], [])
        self.assertNotIn("Porto", [p["name"] for p in r["points"]])

    def test_rapida_sem_escolhas_nao_para(self):
        for estilo in ("rapida", "economica", "cenica"):
            r = self._rota(estilo)
            self.assertEqual(r["stops"], [], estilo)
            self.assertFalse(r["direct"], estilo)

    def test_conforto_para_nas_cidades_do_caminho(self):
        r = self._rota("conforto")
        self.assertGreater(len(r["stops"]), 2)
        nomes = [p["name"] for p in r["points"] if p["stop"]]
        self.assertEqual(nomes[0], "Lisboa")
        self.assertEqual(nomes[-1], "Berlin")
        # cada paragem intermedia tem tempo de embarque (o destino e chegada)
        self.assertTrue(all(p["dwell"] > 0 for p in r["points"]
                            if p["stop"] and p["kind"] == "via"))

    def test_economica_paga_menos_portagens(self):
        rapida = self._rota("rapida")
        economica = self._rota("economica")
        self.assertLess(economica["costs"]["tolls"], rapida["costs"]["tolls"])

    def test_conforto_demora_mais_que_rapida(self):
        self.assertGreater(self._rota("conforto")["total_min"], self._rota("rapida")["total_min"])

    def test_horario_do_direto_bate_certo(self):
        r = self._rota("direta")
        self.assertGreater(r["points"][-1]["arrive_min"], r["points"][0]["depart_min"])


def _tk_disponivel():
    try:
        import tkinter as tk
        raiz = tk.Tk()
        raiz.destroy()
        return True
    except Exception:
        return False


@unittest.skipUnless(_tk_disponivel(), "sem ambiente grafico")
class PerfisNaInterface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        from ui import appwindow, theme

        cls.tmp = tempfile.TemporaryDirectory()
        cls._dir_antigo = appwindow.SETTINGS_DIR
        cls._path_antigo = appwindow.SETTINGS_PATH
        appwindow.SETTINGS_DIR = cls.tmp.name
        appwindow.SETTINGS_PATH = os.path.join(cls.tmp.name, "settings.json")
        cls.root = tk.Tk()
        cls.root.geometry("1400x900")
        theme.init(cls.root)
        cls.app = appwindow.AppWindow(cls.root)
        try:
            cls.root.after_cancel(cls.app._prebuild_after)
        except Exception:
            pass
        cls._pump(0.5)
        cls.app.settings["style"] = "rapida"
        cls.app.seg.set("rapida")

    @classmethod
    def tearDownClass(cls):
        from ui import appwindow

        try:
            cls.app._parar()
        except Exception:
            cls.app._running = False
        try:
            cls.root.destroy()
        except Exception:
            pass
        appwindow.SETTINGS_DIR = cls._dir_antigo
        appwindow.SETTINGS_PATH = cls._path_antigo
        cls.tmp.cleanup()

    @classmethod
    def _pump(cls, segundos=0.2):
        fim = time.time() + segundos
        while time.time() < fim:
            cls.root.update()
            time.sleep(0.01)

    def setUp(self):
        self.pedidos = []
        self.app._generate = lambda silent=False: self.pedidos.append(silent)
        self.app._toast = lambda *a, **k: None
        self.app.stops = []
        self.app.settings["stops"] = []
        self.app.settings["style"] = "rapida"
        self.app.seg.set("rapida")
        self.app._update_style_hint()

    def test_seletor_tem_cinco_perfis(self):
        self.assertEqual([k for k, _ in self.app.seg.options],
                         ["rapida", "direta", "economica", "cenica", "conforto"])
        self.assertEqual(len(self.app.seg.buttons), 5)

    def test_cada_botao_muda_o_perfil_e_a_dica(self):
        from ui import appwindow

        for chave, botao in self.app.seg.buttons.items():
            botao.event_generate("<ButtonPress-1>", x=4, y=4)
            botao.event_generate("<ButtonRelease-1>", x=4, y=4)
            self._pump(0.05)
            self.assertEqual(self.app.settings["style"], chave)
            self.assertEqual(self.app.seg.value, chave)
            self.assertEqual(self.app.style_hint.cget("text"),
                             appwindow.PROFILE_BY_KEY[chave][1])
        self.assertTrue(self.pedidos, "trocar de perfil tem de pedir nova rota")

    def test_direta_limpa_paragens_escolhidas(self):
        self.app._apply_stops(["porto", "paris"])
        self.app.seg.set("direta", notify=True)
        self.assertEqual(self.app.settings["style"], "direta")
        self.assertEqual(self.app.stops, [])
        self.assertEqual(self.app.settings["stops"], [])

    def test_escolher_paragem_com_perfil_direto_volta_a_rapida(self):
        self.app.seg.set("direta", notify=True)
        self.app._apply_stops(["porto"])
        self.assertEqual(self.app.settings["style"], "rapida")
        self.assertEqual(self.app.seg.value, "rapida")
        self.assertEqual(self.app.stops, ["porto"])

    def test_aviso_sem_paragens_muda_no_conforto(self):
        self.app.seg.set("conforto", notify=True)
        self._pump(0.05)
        self.assertIn("Conforto", self.app.stops_empty_lbl.cget("text"))
        self.app.seg.set("rapida", notify=True)
        self._pump(0.05)
        self.assertIn("segue direta", self.app.stops_empty_lbl.cget("text"))


if __name__ == "__main__":
    unittest.main()
