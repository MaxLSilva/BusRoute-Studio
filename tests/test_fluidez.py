"""Medidor automatico de fluidez da interface.

Corre a interface num mainloop verdadeiro (sem ciclos artificiais de
update/sleep, que distorcem a medida no Windows) e atravessa todas as vistas e
interacoes com um batimento de ~60 Hz. Um cronometro agendado a cada 16 ms
mede quanto o event loop atrasou cada batimento: se algo bloquear, o desvio
sobe e o teste falha. E o teste que garante "a interface nao engasga".

Limites: media < 60 ms e pior batimento < 260 ms. A lista de cidades nasce em
lotes (o seletor abre em ~40 ms e preenche-se no ciclo seguinte), por isso a
media sobe um pouco enquanto enche; o limite tem folga para maquinas mais
carregadas sem deixar passar um bloqueio de meio segundo, que era o problema
original (a abrir o seletor, ~1 s de event loop parado).
"""

# Sem rede nos testes: o guard desliga o TileCache do HaulMP na AppWindow.
import os as _os
_os.environ.setdefault("BRS_SEM_REDE", "1")

import os
import tempfile
import time
import unittest


def _tk_disponivel():
    try:
        import tkinter as tk
        raiz = tk.Tk()
        raiz.destroy()
        return True
    except Exception:
        return False


@unittest.skipUnless(_tk_disponivel(), 'sem ambiente grafico')
class Fluidez(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        from ui import appwindow, theme, gfx

        cls.tmp = tempfile.TemporaryDirectory()
        cls._dir_antigo = appwindow.SETTINGS_DIR
        cls._path_antigo = appwindow.SETTINGS_PATH
        appwindow.SETTINGS_DIR = cls.tmp.name
        appwindow.SETTINGS_PATH = os.path.join(cls.tmp.name, 'settings.json')
        cls.root = tk.Tk()
        cls.root.geometry('1400x900')
        theme.init(cls.root)
        gfx.iniciar(cls.root)          # o app real corre com o motor: medir o mesmo cenario
        cls.app = appwindow.AppWindow(cls.root)
        cls._pump(1.0)
        # aquecimento: rota inicial + pre-build das vistas (custos unicos)
        fim = time.time() + 14.0
        while time.time() < fim and (cls.app.route is None or len(cls.app.views) < 6):
            cls._pump(0.25)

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

    def setUp(self):
        mudancas = {}
        for nome, substituto in (("_generate", lambda silent=False: None),
                                 ("_self_setup_telemetry", lambda: None)):
            original = getattr(self.app, nome)
            mudancas[nome] = original
            setattr(self.app, nome, substituto)
        self.addCleanup(lambda: [setattr(self.app, k, v) for k, v in mudancas.items()])

    def test_prebuild_constroi_as_cinco_vistas(self):
        fim = time.time() + 14.0
        while time.time() < fim and len(self.app.views) < 5:
            self._pump(0.25)
        self.assertEqual(len(self.app.views), 5, "pre-build das vistas nao terminou")

    def test_percorre_as_vistas_sem_bloqueios(self):
        """Cenario completo dentro de um mainloop real, medindo o event loop."""
        fim = time.time() + 14.0
        while time.time() < fim and (self.app.route is None or len(self.app.views) < 5):
            self._pump(0.25)
        root = self.root
        app = self.app
        batidas = []
        estado = {"t": time.perf_counter(), "ativa": True, "passo": "inicio"}

        def pulso():
            if not estado["ativa"]:
                return
            agora = time.perf_counter()
            batidas.append(((agora - estado["t"]) * 1000.0, estado["passo"]))
            estado["t"] = agora
            estado["id"] = root.after(16, pulso)

        estado["id"] = root.after(16, pulso)

        passos = []
        for _ in range(2):
            for vista in ("plan", "cargas", "live", "conquistas", "fleet"):
                passos.append(("vista", vista))
        passos.append(("vista", "plan"))
        for estilo in ("cenica", "economica", "rapida"):
            passos.append(("estilo", estilo))
        passos.append(("dialogo", None))

        def fechar_dialogo():
            from ui.widgets import ChoiceDialog
            for caixa in [w for w in root.winfo_children() if isinstance(w, ChoiceDialog)]:
                caixa._fechar()   # o caminho da app: withdraw + destroy em lotes

        def passo(i=0):
            if i >= len(passos):
                root.after(250, terminar)
                return
            tipo, arg = passos[i]
            estado["passo"] = "%s %s" % (tipo, arg)
            try:
                if tipo == "vista":
                    app._set_view(arg)
                elif tipo == "estilo":
                    if getattr(app, "seg", None) is not None:
                        app.seg.set(arg, notify=True)
                elif tipo == "dialogo":
                    app._pick_stops()
                    root.after(120, fechar_dialogo)
                    root.after(240, lambda: passo(i + 1))
                    return
            except Exception:
                pass
            root.after(110, lambda: passo(i + 1))

        def terminar():
            estado["ativa"] = False
            try:
                root.after_cancel(estado.get("id"))   # nao deixar o batimento pendente
            except Exception:
                pass
            root.quit()            # sai do mainloop; a raiz continua viva

        root.after(60, passo)
        root.mainloop()

        self.assertGreater(len(batidas), 40, "o batimento nao chegou a correr")
        valores = [b[0] for b in batidas]
        medio = sum(valores) / len(valores)
        piores = sorted(batidas, reverse=True)[:5]
        pior = piores[0][0]
        print("\nfluidez: medio=%.1fms pior=%.1fms amostras=%d" % (medio, pior, len(batidas)))
        for delta, passo in piores:
            print("  pior: %6.1f ms  em  %s" % (delta, passo))
        # Corrida unica numa maquina que esta a fazer mais coisas: no mesmo 
        # codigo o medio ja variou entre 33 e 43 ms. Os limites ficam com folga 
        # para o teste medir regressoes reais (bloqueios > 100 ms) e nao o ruido.
        self.assertLess(medio, 60.0, "event loop atrasado em media")
        self.assertLess(pior, 260.0, "houve um bloqueio perceptivel")