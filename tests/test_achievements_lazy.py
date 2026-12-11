"""A lista de conquistas cria so os cartoes que estao a vista.

Antes nasciam os 100+ cartoes de uma vez e a interface parava ~240 ms. Este
teste garante que a montagem e incremental e que, ao rolar, os cartoes
distantes aparecem desenhados.
"""

import os as _os
_os.environ.setdefault("BRS_SEM_REDE", "1")

import os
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


def _linhas(n):
    return [{"key": "k%d" % i, "name": "Conquista %d" % i, "desc": "Descricao",
             "hint": "", "done": False, "ratio": 0.1, "max": 10, "current": 1,
             "group": 0, "dlc_labels": [], "source": "steam", "unlocked_at": 0,
             "plan_kind": "nenhum"} for i in range(n)]


@unittest.skipUnless(_tk_disponivel(), "sem ambiente grafico")
class ConquistasLazy(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from ui import achievementsview, theme

        self.root = tk.Tk()
        self.root.geometry("1100x700")
        theme.init(self.root)
        from busroute.goals import SnapshotSummary
        self.SnapshotSummary = SnapshotSummary
        self.view = achievementsview.AchievementsView(self.root)
        self.view.pack(fill="both", expand=True)
        self._pump(0.2)

    def tearDown(self):
        try:
            if self.view._cards_after is not None:
                self.root.after_cancel(self.view._cards_after)
                self.view._cards_after = None
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def _pump(self, segundos=0.2):
        fim = time.time() + segundos
        while time.time() < fim:
            self.root.update()
            time.sleep(0.01)

    def _snap(self, n=60):
        rows = _linhas(n)
        return self.SnapshotSummary({
            "summary": {"done": 10, "total": n, "left": n - 10, "partial": 4},
            "steam_ok": True, "save_ok": True, "steam_account": "teste",
            "profile_name": "perfil", "garages": 2, "drivers": 3, "hq_city": "Lisboa",
            "rows": rows, "by_group": {0: rows}, "next_up": rows[:6],
        })

    def test_monta_em_etapas_e_desenha_ao_rolar(self):
        self.view.set_snapshot(self._snap(60))
        self._pump(0.5)
        criados = sum(1 for c in self.view.cards if c is not None)
        self.assertLess(criados, 60, "a lista nao pode nascer toda de uma vez")
        visiveis = [c for c in self.view.cards if c is not None and c.winfo_ismapped()]
        self.assertTrue(visiveis, "nenhum cartao visivel")
        self.assertTrue(all(c.find_all() for c in visiveis), "cartoes visiveis por desenhar")
        self.assertEqual(len(self.view._rows_shown), 60)

        self.view.canvas.yview_moveto(1.0)
        self._pump(0.5)
        self.assertGreater(sum(1 for c in self.view.cards if c is not None), criados,
                           "rolar ate ao fim devia criar os cartoes distantes")
        visiveis = [c for c in self.view.cards if c is not None and c.winfo_ismapped()]
        self.assertTrue(visiveis, "a lista ficou vazia depois de rolar")
        self.assertTrue(all(c.find_all() for c in visiveis), "cartoes por desenhar depois de rolar")


if __name__ == "__main__":
    unittest.main()
