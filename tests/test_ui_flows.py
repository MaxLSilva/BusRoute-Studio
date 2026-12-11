"""Fluxos das paragens intermedias na janela principal.

Cobre o que o utilizador faz a mao: escolher paragens, tirar uma, limpar
todas e usar o seletor (aplicar e limpar). Corre sem mostrar janelas.
"""

# Sem rede nos testes: o guard desliga o TileCache do HaulMP na AppWindow.
import os as _os
_os.environ.setdefault("BRS_SEM_REDE", "1")

import os
import tempfile
import time
import unittest
from unittest import mock


def _tk_disponivel():
    try:
        import tkinter as tk
        raiz = tk.Tk()
        raiz.destroy()
        return True
    except Exception:
        return False


@unittest.skipUnless(_tk_disponivel(), 'sem ambiente grafico')
class FluxosParagens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        from ui import appwindow, theme

        cls.tmp = tempfile.TemporaryDirectory()
        cls._dir_antigo = appwindow.SETTINGS_DIR
        cls._path_antigo = appwindow.SETTINGS_PATH
        appwindow.SETTINGS_DIR = cls.tmp.name
        appwindow.SETTINGS_PATH = os.path.join(cls.tmp.name, 'settings.json')
        cls.root = tk.Tk()
        cls.root.geometry('1400x900')
        theme.init(cls.root)
        cls.app = appwindow.AppWindow(cls.root)
        cls._pump(1.0)
        proibidas = {cls.app.settings.get('origin'), cls.app.settings.get('dest')}
        cls.ids = [c['id'] for c in cls.app._owned_cities() if c['id'] not in proibidas]

    @classmethod
    def tearDownClass(cls):
        from ui import appwindow

        try:
            cls.app._parar()      # fecha fios e afters: o teste seguinte mede o loop limpo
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

    def _fechar_caixa(self, caixa):
        """Fecha o seletor pelo ciclo do Tk, como a aplicacao faz.

        `destroy()` direto num Toplevel a partir do codigo de teste faz o Tk 9
        rebentar com access violation no Windows; passar pelo idle e o caminho
        que o utilizador percorre na app e nao trava.
        """
        try:
            if caixa.winfo_exists():
                caixa._fechar()
                self.root.update()
        except Exception:
            pass

    def setUp(self):
        self.chamadas = []
        original = self.app._generate

        def falso(silent=False):
            self.chamadas.append(silent)

        self.app._generate = falso
        self.addCleanup(setattr, self.app, '_generate', original)
        self.app.stops = []
        self.app.settings['stops'] = []
        self.app._render_stop_chips()

    def test_escolher_paragens_cria_chips(self):
        self.app._apply_stops(self.ids[:2])
        self.assertEqual(self.app.stops, self.ids[:2])
        self.assertEqual(self.app.settings['stops'], self.ids[:2])
        self.assertEqual(len(self.app.stops_chips.winfo_children()), 2)
        self.assertEqual(len(self.chamadas), 1)

    def test_tirar_uma_paragem(self):
        self.app._apply_stops(self.ids[:3])
        self.app._remove_stop(self.ids[1])
        self.assertEqual(self.app.stops, [self.ids[0], self.ids[2]])
        self.assertEqual(self.app.settings['stops'], [self.ids[0], self.ids[2]])
        self.assertEqual(len(self.app.stops_chips.winfo_children()), 2)

    def test_limpar_tira_todas(self):
        self.app._apply_stops(self.ids[:2])
        self.app._clear_stops()
        self.assertEqual(self.app.stops, [])
        self.assertEqual(self.app.settings['stops'], [])
        self.assertEqual(len(self.app.stops_chips.winfo_children()), 0)
        self.assertEqual(len(self.chamadas), 2)

    def test_limpar_sem_paragens_nao_rebenta(self):
        self.app._clear_stops()
        self.assertEqual(self.app.stops, [])
        self.assertEqual(len(self.chamadas), 0)

    def test_seletor_aplica_escolha(self):
        from ui.widgets import ChoiceDialog

        self.app._pick_stops()
        self._pump(0.1)
        dialogos = [w for w in self.root.winfo_children() if isinstance(w, ChoiceDialog)]
        self.assertTrue(dialogos, 'o seletor de paragens nao abriu')
        caixa = dialogos[-1]
        self.addCleanup(self._fechar_caixa, caixa)
        chaves = [o['key'] for o in caixa.options][:2]
        for chave in chaves:
            caixa._pick(chave)
        caixa._apply()
        self.assertEqual(self.app.stops, chaves)
        self.assertEqual(len(self.app.stops_chips.winfo_children()), 2)

    def test_seletor_limpar_desmarca(self):
        from ui.widgets import ChoiceDialog

        self.app._pick_stops()
        self._pump(0.1)
        caixa = [w for w in self.root.winfo_children() if isinstance(w, ChoiceDialog)][-1]
        self.addCleanup(self._fechar_caixa, caixa)
        for chave in [o['key'] for o in caixa.options][:3]:
            caixa._pick(chave)
        self.assertEqual(len(caixa.selected), 3)
        caixa._limpar()
        self.assertEqual(caixa.selected, [])
        self.assertTrue(caixa.count.cget('text').startswith('0 de'))

    def _info_arranque(self):
        return {
            'truckersmp': {'ok': True, 'path': r'C:\TMP\TruckersMP-Launcher.exe',
                           'running': False, 'game_running': False,
                           'hint': r'C:\TMP\TruckersMP-Launcher.exe'},
            'normal': {'ok': False, 'path': None, 'running': False, 'hint': None},
            'haulmp': {'ok': True, 'path': r'C:\HaulMP\HaulMP.exe',
                       'running': True, 'hint': r'C:\HaulMP\HaulMP.exe'},
        }

    def test_dialogo_de_arranque_mostra_deteccao(self):
        from ui import appwindow
        from ui.widgets import ChoiceDialog

        info = self._info_arranque()
        with mock.patch.object(appwindow.launcher, 'detect', return_value=info):
            self.app._open_launcher()
        self._pump(0.1)
        caixas = [w for w in self.root.winfo_children() if isinstance(w, ChoiceDialog)]
        self.assertTrue(caixas, 'o seletor de arranque nao abriu')
        caixa = caixas[-1]
        self.addCleanup(self._fechar_caixa, caixa)
        self.assertEqual([o['key'] for o in caixa.options],
                         ['truckersmp', 'normal', 'haulmp'])
        self.assertEqual([o['meta'] for o in caixa.options],
                         ['pronto', 'em falta', 'a correr'])
        self.assertEqual(caixa.options[0]['name'], 'TruckersMP')
        self.assertEqual(caixa.options[1]['meta_fg'], appwindow.T.DIM)

    def test_lancar_guarda_ultima_escolha(self):
        from ui import appwindow

        info = self._info_arranque()
        with mock.patch.object(appwindow.launcher, 'launch',
                               return_value=(True, 'HaulMP a abrir.')) as abrir, \
                mock.patch.object(self.app, '_toast') as toast:
            self.app._launch_mode('haulmp', info)
        abrir.assert_called_once_with('haulmp', info)
        toast.assert_called_once_with('HaulMP a abrir.', 'ok')
        self.assertEqual(self.app.settings['launch_mode'], 'haulmp')

    def test_botao_jogar_esta_no_cabecalho(self):
        self.assertTrue(self.app.play_btn.winfo_ismapped())
        self.assertTrue(self.app.play_btn.winfo_exists())


if __name__ == '__main__':
    unittest.main()