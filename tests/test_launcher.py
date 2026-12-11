import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from busroute import launcher as L  # noqa: E402


def _touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(b"MZ")


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.local = os.path.join(self.root, "Local")
        self.programs = os.path.join(self.root, "Programs")
        self.env = {"LOCALAPPDATA": self.local, "PROGRAMFILES": self.programs,
                    "PROGRAMFILES(X86)": os.path.join(self.root, "Programs86")}

    def tearDown(self):
        self.tmp.cleanup()

    def detect(self, **kw):
        kw.setdefault("registo", [])
        kw.setdefault("processos", [])
        kw.setdefault("game", None)
        kw.setdefault("steam", None)
        return L.detect(env=self.env, **kw)


class DetetarTruckersMP(_Base):
    def test_encontra_na_pasta_local(self):
        alvo = os.path.join(self.local, "TruckersMP", "TruckersMP-Launcher.exe")
        _touch(alvo)
        estado = self.detect()["truckersmp"]
        self.assertTrue(estado["ok"])
        self.assertEqual(estado["path"], os.path.normpath(alvo))

    def test_encontra_pelo_registo(self):
        pasta = os.path.join(self.root, "TMP Custom")
        alvo = os.path.join(pasta, "TruckersMP-Launcher.exe")
        _touch(alvo)
        estado = self.detect(registo=[("TruckersMP Launcher", pasta)])["truckersmp"]
        self.assertTrue(estado["ok"])
        self.assertEqual(estado["path"], os.path.normpath(alvo))

    def test_usa_a_versao_app_mais_recente(self):
        for versao in ("app-1.2.0", "app-1.3.19", "app-1.4.0"):
            _touch(os.path.join(self.local, "TruckersMP", versao, "TruckersMP-Launcher.exe"))
        estado = self.detect()["truckersmp"]
        self.assertTrue(estado["ok"])
        self.assertIn("app-1.4.0", estado["path"])

    def test_ausente(self):
        estado = self.detect()["truckersmp"]
        self.assertFalse(estado["ok"])
        self.assertIsNone(estado["path"])
        self.assertEqual(L.state_text("truckersmp", estado), "em falta")

    def test_rotulo_sem_pasta_nao_engana(self):
        estado = self.detect(registo=[("TruckersMP Launcher Antigo", "")])["truckersmp"]
        self.assertFalse(estado["ok"])

    def test_processo_do_launcher(self):
        _touch(os.path.join(self.local, "TruckersMP", "TruckersMP-Launcher.exe"))
        estado = self.detect(processos=["TruckersMP-Launcher.exe"])["truckersmp"]
        self.assertTrue(estado["running"])
        self.assertEqual(L.state_text("truckersmp", estado), "launcher aberto")

    def test_jogo_aberto_sem_launcher(self):
        _touch(os.path.join(self.local, "TruckersMP", "TruckersMP-Launcher.exe"))
        estado = self.detect(processos=["eurotrucks2.exe"])["truckersmp"]
        self.assertFalse(estado["running"])
        self.assertTrue(estado["game_running"])
        self.assertEqual(L.state_text("truckersmp", estado), "ETS2 aberto")


class DetetarETS2(_Base):
    def test_jogo_e_steam(self):
        jogo = os.path.join(self.root, "Euro Truck Simulator 2")
        steam = os.path.join(self.root, "Steam")
        estado = self.detect(game=jogo, steam=steam)["normal"]
        self.assertTrue(estado["ok"])
        self.assertEqual(estado["path"], os.path.join(jogo, "bin", "win_x64", "eurotrucks2.exe"))
        self.assertEqual(estado["steam"], steam)
        self.assertEqual(L.state_text("normal", estado), "pronto")

    def test_so_steam_continua_a_arrancar(self):
        estado = self.detect(game=None, steam=os.path.join(self.root, "Steam"))["normal"]
        self.assertTrue(estado["ok"])
        self.assertEqual(estado["hint"], "Steam encontrado")

    def test_sem_nada(self):
        estado = self.detect(game=None, steam=None)["normal"]
        self.assertFalse(estado["ok"])
        self.assertIn("não instalado", estado["hint"])

    def test_jogo_a_correr(self):
        estado = self.detect(processos=["eurotrucks2.exe"], steam="x")["normal"]
        self.assertTrue(estado["running"])
        self.assertEqual(L.state_text("normal", estado), "a correr")


class DetetarHaulMP(_Base):
    def test_encontra_atualizador(self):
        alvo = os.path.join(self.local, "HaulMP", "HaulMP.exe")
        _touch(alvo)
        estado = self.detect()["haulmp"]
        self.assertTrue(estado["ok"])
        self.assertEqual(estado["path"], os.path.normpath(alvo))

    def test_encontra_launcher_da_versao(self):
        alvo = os.path.join(self.local, "HaulMP", "Client", "versions", "915", "launcher",
                            "HaulMP.Launcher.exe")
        _touch(alvo)
        estado = self.detect()["haulmp"]
        self.assertTrue(estado["ok"])
        self.assertIn(os.path.join("versions", "915", "launcher"), estado["path"])

    def test_ausente(self):
        estado = self.detect()["haulmp"]
        self.assertFalse(estado["ok"])
        self.assertEqual(L.state_text("haulmp", estado), "em falta")

    def test_processo(self):
        _touch(os.path.join(self.local, "HaulMP", "HaulMP.exe"))
        estado = self.detect(processos=["HaulMP.Launcher.exe"])["haulmp"]
        self.assertTrue(estado["running"])
        self.assertEqual(L.state_text("haulmp", estado), "a correr")


class Arrancar(_Base):
    def setUp(self):
        super().setUp()
        self.chamadas = []
        self.tmp_exe = os.path.join(self.local, "TruckersMP", "TruckersMP-Launcher.exe")
        _touch(self.tmp_exe)
        self.haul_exe = os.path.join(self.local, "HaulMP", "HaulMP.exe")
        _touch(self.haul_exe)
        self.steam = os.path.join(self.root, "Steam")
        _touch(os.path.join(self.steam, "steam.exe"))
        self.jogo = os.path.join(self.root, "Euro Truck Simulator 2")
        self.base = self.detect(game=self.jogo, steam=self.steam)

    def spawn(self, args, cwd=None):
        self.chamadas.append((list(args), cwd))

    def test_truckersmp(self):
        ok, msg = L.launch("truckersmp", self.base, spawn=self.spawn)
        self.assertTrue(ok)
        self.assertIn("TruckersMP", msg)
        self.assertEqual(self.chamadas[0][0], [self.tmp_exe])

    def test_truckersmp_usa_pasta_da_versao(self):
        versao = os.path.join(self.local, "TruckersMP", "app-2.0.0")
        os.makedirs(versao)
        ok, _ = L.launch("truckersmp", self.base, spawn=self.spawn)
        self.assertTrue(ok)
        self.assertEqual(self.chamadas[0][1], versao)

    def test_ets2_normal_pela_steam(self):
        ok, msg = L.launch("normal", self.base, spawn=self.spawn)
        self.assertTrue(ok)
        self.assertEqual(self.chamadas[0][0], [os.path.join(self.steam, "steam.exe"),
                                               "-applaunch", "227300"])
        self.assertIn("ETS2", msg)

    def test_ets2_normal_sem_steam_usa_protocolo(self):
        base = self.detect(game=self.jogo, steam=None)
        with mock.patch.object(L.os, "startfile") as startfile:
            ok, _ = L.launch("normal", base, spawn=self.spawn)
        self.assertTrue(ok)
        startfile.assert_called_once_with("steam://rungameid/227300")

    def test_haulmp(self):
        ok, msg = L.launch("haulmp", self.base, spawn=self.spawn)
        self.assertTrue(ok)
        self.assertEqual(self.chamadas[0][0], [self.haul_exe])
        self.assertEqual(self.chamadas[0][1], os.path.dirname(self.haul_exe))
        self.assertIn("HaulMP", msg)

    def test_recusa_em_falta(self):
        vazio = L.detect(env={"LOCALAPPDATA": os.path.join(self.root, "Vazio")},
                         registo=[], processos=[], game=None, steam=None)
        for modo in L.modes():
            ok, msg = L.launch(modo, vazio, spawn=self.spawn)
            self.assertFalse(ok)
            self.assertIn("não está instalado", msg)
        self.assertEqual(self.chamadas, [])

    def test_recusa_com_jogo_aberto(self):
        base = self.detect(game=self.jogo, steam=self.steam, processos=["eurotrucks2.exe"])
        for modo in ("truckersmp", "normal"):
            ok, msg = L.launch(modo, base, spawn=self.spawn)
            self.assertFalse(ok)
            self.assertIn("já está aberto", msg)
        self.assertEqual(self.chamadas, [])

    def test_recusa_launcher_ja_aberto(self):
        base = self.detect(game=self.jogo, steam=self.steam,
                           processos=["truckersmp-launcher.exe"])
        ok, msg = L.launch("truckersmp", base, spawn=self.spawn)
        self.assertFalse(ok)
        self.assertIn("já está aberto", msg)

    def test_recusa_haulmp_aberto(self):
        base = self.detect(game=self.jogo, steam=self.steam, processos=["haulmp.launcher.exe"])
        ok, msg = L.launch("haulmp", base, spawn=self.spawn)
        self.assertFalse(ok)
        self.assertIn("já está aberto", msg)

    def test_erro_do_sistema_nao_rebenta(self):
        def falhar(*a, **k):
            raise OSError("acesso negado")
        ok, msg = L.launch("truckersmp", self.base, spawn=falhar)
        self.assertFalse(ok)
        self.assertIn("acesso negado", msg)

    def test_modo_desconhecido(self):
        ok, msg = L.launch("outro", self.base, spawn=self.spawn)
        self.assertFalse(ok)
        self.assertIn("desconhecido", msg)


class Detalhes(unittest.TestCase):
    def test_cwd_da_versao_mais_recente(self):
        with tempfile.TemporaryDirectory() as raiz:
            for versao in ("app-1.0.0", "app-1.10.0", "app-1.9.0"):
                os.makedirs(os.path.join(raiz, versao))
            caminho = os.path.join(raiz, "TruckersMP-Launcher.exe")
            _touch(caminho)
            # ordenação lexical (como o glob) põe 1.9.0 à frente de 1.10.0
            self.assertEqual(L._cwd_tmp(caminho), os.path.join(raiz, "app-1.9.0"))

    def test_cache_de_processos(self):
        with mock.patch.object(L, "_snapshot_names", return_value=frozenset({"a.exe"})) as snap:
            L._proc_cache["stamp"] = 0
            self.assertEqual(L.running_processes(ttl=60), frozenset({"a.exe"}))
            self.assertEqual(L.running_processes(ttl=60), frozenset({"a.exe"}))
            self.assertEqual(snap.call_count, 1)

    def test_snapshot_traz_processos_reais(self):
        nomes = L._snapshot_names()
        if nomes is None:                       # plataforma sem Toolhelp
            self.skipTest("snapshot indisponível")
        self.assertIn("python.exe", nomes)

    def test_rotulos(self):
        self.assertEqual([L.mode_label(m) for m in L.modes()],
                         ["TruckersMP", "ETS2 normal", "HaulMP"])


if __name__ == "__main__":
    unittest.main()
