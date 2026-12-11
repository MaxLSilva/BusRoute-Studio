import json
import os
import sys
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from busroute import goals  # noqa: E402


class _Proc:
    def __init__(self, done=False, out="", tempo=0):
        self.done = done
        self.out = out
        self.tempo = tempo
        self.killed = False
        self.communicates = 0

    def poll(self):
        return 0 if self.done else None

    def communicate(self, timeout=None):
        self.communicates += 1
        if self.tempo:
            time.sleep(self.tempo)
        return self.out, ""

    def kill(self):
        self.killed = True
        self.done = True


class LeitorConquistas(unittest.TestCase):
    def setUp(self):
        self._antes = dict(goals._READER)
        goals._READER.update({"busy": None, "snapshot": None, "key": None,
                              "error": None, "started": 0.0,
                              "out": None, "done": False})
        self.addCleanup(lambda: goals._READER.update(self._antes))

    def test_nao_espera_pelo_processo(self):
        proc = _Proc(done=False)
        goals._READER.update({"busy": proc, "started": time.monotonic()})
        self.assertIsNone(goals.poll_reader())
        self.assertEqual(proc.communicates, 0, "poll_reader não pode bloquear no communicate")

    def test_le_o_resultado_quando_termina(self):
        dados = {"summary": {"done": 3, "total": 10, "left": 7, "partial": 1},
                 "steam_ok": True, "save_ok": True, "steam_account": "rocke",
                 "rows": [], "by_group": {}}
        proc = _Proc(done=True, out=json.dumps(dados))
        goals._READER.update({"busy": proc, "started": time.monotonic(),
                              "done": True, "out": proc.out})
        with mock.patch.object(goals, "_sources_key", return_value=("k",)):
            estado, snap = goals.poll_reader()
        self.assertEqual(estado, "ok")
        self.assertEqual(snap.summary()["done"], 3)
        self.assertEqual(snap.steam["account"], "rocke")
        self.assertIsNone(goals._READER["busy"])

    def test_processo_encravado_e_abandonado(self):
        proc = _Proc(done=False)
        goals._READER.update({"busy": proc, "started": time.monotonic() - 40})
        estado, msg = goals.poll_reader()
        self.assertEqual(estado, "err")
        self.assertIn("demorou", msg)
        self.assertTrue(proc.killed)
        self.assertIsNone(goals._READER["busy"])

    def test_saida_ilegivel_nao_rebenta(self):
        proc = _Proc(done=True, out="nao e json")
        goals._READER.update({"busy": proc, "started": time.monotonic(),
                              "done": True, "out": proc.out})
        estado, msg = goals.poll_reader()
        self.assertEqual(estado, "err")
        self.assertIn("ilegivel", msg)

    def test_sem_leitor(self):
        self.assertIsNone(goals.poll_reader())


if __name__ == "__main__":
    unittest.main()
