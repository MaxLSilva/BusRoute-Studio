"""Interacao do mapa: botoes de zoom, roda, arrasto e teclas.

Estes testes existem porque os botoes do mapa chegavam a ser desenhados mas o
clique nao fazia nada: agora o canvas trata os botoes por coordenadas e o
comportamento fica aqui guardado.
"""
import time
import tkinter as tk
import unittest
from unittest import mock

from busroute import router
from busroute.data import DLC_ORDER
from ui import theme
from ui.mapview import MapView

ALL = [d for d, _ in DLC_ORDER]


def pump(root, segundos=0.15):
    fim = time.time() + segundos
    while time.time() < fim:
        root.update()
        time.sleep(0.005)


class MapaInterativo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rota = router.plan_route("lisboa", "madrid", dlcs=ALL)

    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry("520x360")
        theme.init(self.root)
        self.mapa = MapView(self.root, height=340, width=500)
        self.mapa.pack(fill="both", expand=True)
        self.mapa.set_route(self.rota, self.rota["points"])
        pump(self.root, 0.4)

    def tearDown(self):
        try:
            self.mapa._stop_anim()
            self.root.destroy()
        except tk.TclError:
            pass

    # ------------------------------------------------------------ auxiliares
    def _zona(self, qual):
        for x0, y0, x1, y1, q in self.mapa._ctl_zones:
            if q == qual:
                return (x0 + x1) // 2, (y0 + y1) // 2
        self.fail("botao %r nao foi desenhado" % qual)

    def _clique(self, x, y):
        self.mapa.event_generate("<ButtonPress-1>", x=x, y=y)
        pump(self.root, 0.03)
        self.mapa.event_generate("<ButtonRelease-1>", x=x, y=y)
        pump(self.root, 0.12)

    # ---------------------------------------------------------------- testes
    def test_botoes_sao_desenhados_e_hit_testados(self):
        self.assertEqual(len(self.mapa._ctl_zones), 4)
        for qual in ("mais", "menos", "tresd", "reset"):
            x, y = self._zona(qual)
            self.assertEqual(self.mapa._ctl_no_ponto(x, y), qual)
        self.assertIsNone(self.mapa._ctl_no_ponto(6, 6))

    def test_botao_mais_amplia(self):
        x, y = self._zona("mais")
        antes = self.mapa._zoom
        self._clique(x, y)
        self.assertGreater(self.mapa._zoom, antes)

    def test_botao_menos_reduz(self):
        x, y = self._zona("mais")
        self._clique(x, y)
        ampliado = self.mapa._zoom
        x, y = self._zona("menos")
        self._clique(x, y)
        self.assertLess(self.mapa._zoom, ampliado)

    def test_botao_3d_alterna(self):
        x, y = self._zona("tresd")
        self.assertFalse(self.mapa._tres_d)
        self._clique(x, y)
        self.assertTrue(self.mapa._tres_d)
        self._clique(x, y)
        self.assertFalse(self.mapa._tres_d)

    def test_botao_recentrar_volta_ao_inicio(self):
        x, y = self._zona("mais")
        self._clique(x, y)
        self.mapa._pan = [80.0, 40.0]
        x, y = self._zona("reset")
        self._clique(x, y)
        self.assertEqual(self.mapa._zoom, 1.0)
        self.assertEqual(self.mapa._pan, [0.0, 0.0])

    def test_clicar_num_botao_nao_arrasta_o_mapa(self):
        x, y = self._zona("mais")
        self.mapa.event_generate("<ButtonPress-1>", x=x, y=y)
        self.mapa.event_generate("<B1-Motion>", x=x + 40, y=y + 30)
        self.mapa.event_generate("<ButtonRelease-1>", x=x + 40, y=y + 30)
        pump(self.root, 0.1)
        self.assertEqual(self.mapa._pan, [0.0, 0.0])

    def test_roda_do_rato_amplia(self):
        w, h = self.mapa.winfo_width(), self.mapa.winfo_height()
        antes = self.mapa._zoom
        self.mapa.event_generate("<MouseWheel>", x=w // 2, y=h // 2, delta=120)
        pump(self.root, 0.1)
        self.assertGreater(self.mapa._zoom, antes)

    def test_arrastar_move_o_mapa(self):
        w, h = self.mapa.winfo_width(), self.mapa.winfo_height()
        self.mapa.event_generate("<ButtonPress-1>", x=w // 2, y=h // 2)
        self.mapa.event_generate("<B1-Motion>", x=w // 2 + 50, y=h // 2 + 25)
        self.mapa.event_generate("<ButtonRelease-1>", x=w // 2 + 50, y=h // 2 + 25)
        pump(self.root, 0.1)
        self.assertAlmostEqual(self.mapa._pan[0], 50, delta=3)
        self.assertAlmostEqual(self.mapa._pan[1], 25, delta=3)

    def test_arrastar_move_sem_redesenhar_tudo(self):
        """Durante o arrasto os itens deslocam-se; so no fim ha um desenho."""
        w, h = self.mapa.winfo_width(), self.mapa.winfo_height()
        original = self.mapa._draw
        with mock.patch.object(self.mapa, "_draw", wraps=original) as desenho:
            self.mapa.event_generate("<ButtonPress-1>", x=w // 2, y=h // 2)
            self.mapa.event_generate("<B1-Motion>", x=w // 2 + 40, y=h // 2 + 20)
            pump(self.root, 0.08)
            self.assertFalse(desenho.called, "arrastar nao pode redesenhar o mapa todo")
            self.assertTrue(self.mapa.find_withtag("mapa_pan"), "os itens do mapa devem mover-se juntos")
            self.mapa.event_generate("<ButtonRelease-1>", x=w // 2 + 40, y=h // 2 + 20)
            pump(self.root, 0.08)
            self.assertTrue(desenho.called, "no fim do arrasto o mapa e redesenhado uma vez")

    def test_teclado_amplia_e_recentra(self):
        self.mapa.focus_force()
        pump(self.root, 0.05)
        self.mapa.event_generate("<KeyPress-plus>")
        pump(self.root, 0.1)
        self.assertGreater(self.mapa._zoom, 1.0)
        self.mapa.event_generate("<KeyPress-0>")
        pump(self.root, 0.1)
        self.assertEqual(self.mapa._zoom, 1.0)
        self.assertEqual(self.mapa._pan, [0.0, 0.0])

    def test_hover_acende_o_botao(self):
        x, y = self._zona("mais")
        self.mapa.event_generate("<Motion>", x=x, y=y)
        pump(self.root, 0.1)
        self.assertEqual(self.mapa._ctl_hover, "mais")
        self.mapa.event_generate("<Motion>", x=6, y=6)
        pump(self.root, 0.1)
        self.assertIsNone(self.mapa._ctl_hover)


if __name__ == "__main__":
    unittest.main()
