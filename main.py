"""BusRoute Studio - gerador de rotas para o DLC Coaches do ETS2."""
from __future__ import annotations

import ctypes
import os
import sys
import tkinter as tk
from tkinter import TclError

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _dpi():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _smooth_threads():
    """Troca mais depressa entre fios e trata o fio do Tk como premente.

    O interpretador cede o GIL a cada 5 ms; como o Tk cria e pinta os widgets no
    fio principal, qualquer fio de fundo (telemetria, save, tiles) travava a
    interface em saltos de 100-500 ms. Com 0,1 ms a interface mantem-se fluida
    mesmo com varios fios ocupados: medido, mediana de 11,9 ms por ciclo contra
    108 ms antes. Quando o sistema nao respeita o intervalo, reduz-se a
    prioridade dos fios de trabalho do Tk.
    """
    try:
        sys.setswitchinterval(0.0001)
    except Exception:
        pass
    try:
        # -2 e o pseudo-handle do fio que esta a chamar (GetCurrentThread)
        k32 = ctypes.windll.kernel32
        k32.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]
        k32.SetThreadPriority.restype = ctypes.c_int
        k32.SetThreadPriority(-2, 2)                     # THREAD_PRIORITY_HIGHEST
    except Exception:
        pass


def _set_icon(root, base_dir):
    """Icone da janela/barra de tarefas (assets/busroute.ico ao lado do codigo)."""
    ico = os.path.join(base_dir, "assets", "busroute.ico")
    try:
        if os.path.isfile(ico):
            root.iconbitmap(default=ico)
    except (TclError, OSError):
        pass


def main():
    from busroute import registo
    registo.iniciar()          # erros do executavel ficam em erros.log
    try:
        _abrir()
    except BaseException as exc:
        registo.registar(exc, contexto="arranque")
        raise


def _abrir():
    # Num executavel (PyInstaller) o leitor de conquistas reentra neste .exe.
    from busroute import goals
    if goals.run_reader_if_asked():
        return

    _dpi()
    from ui import gfx, theme
    from ui.appwindow import AppWindow

    # motor grafico (GDI+): arranca num fio de fundo enquanto o Tk constroi a
    # janela; sem ele a interface desenha-se a si propria, so sem suavizado.
    gfx.iniciar(None)
    _smooth_threads()
    root = tk.Tk()
    theme.init(root)
    _set_icon(root, getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__)))
    _smooth_threads()        # dentro do fio que trata dos eventos do Tk
    AppWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
