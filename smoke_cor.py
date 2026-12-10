"""Fumo de cores: mostra bg/fg de uma amostra de widgets no tema claro.

A janela nunca aparece no ecra: a raiz fica withdrawn e o script limita-se a
construir a arvore de widgets e a ler as cores. Sem rede (o feed do HaulMP e
trocado por um stub) e com um settings.json temporario, para nao mexer nas
preferencias do utilizador.

Uso:
    python smoke_cor.py                    # tema aurora, vista de planeamento
    python smoke_cor.py areia              # outro tema
    python smoke_cor.py aurora --vistas    # percorre tambem as outras vistas
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, RAIZ)

# cores nativas do Tk/Windows: se aparecerem num tema da app, itens herdados
# a janela fica com caixas do sistema (cinzento, preto) pelo meio
NATIVAS = {"#f0f0f0", "#d9d9d9", "#d4d0c8", "#ececec", "SystemButtonFace",
           "SystemWindow", "SystemButtonText", "#000000"}


class _FeedFalso:
    """Feed do HaulMP sem rede: o fumo mede cores, nao jogadores."""

    def start(self, *a, **kw):
        pass

    def stop(self):
        pass


def _app(tema, com_vistas):
    import tkinter as tk
    import ui.appwindow as aw
    from ui import theme

    tmp = tempfile.TemporaryDirectory()
    aw.SETTINGS_DIR = tmp.name
    aw.SETTINGS_PATH = os.path.join(tmp.name, "settings.json")
    with open(aw.SETTINGS_PATH, "w", encoding="utf-8") as fh:
        json.dump({"theme": tema}, fh)
    aw.haulmp.Feed = lambda *a, **k: _FeedFalso()
    raiz = tk.Tk()
    raiz.withdraw()
    theme.init(raiz)
    app = aw.AppWindow(raiz)
    app._running = False
    if app._init_after:
        app.root.after_cancel(app._init_after)
        app._init_after = None
    _pump(raiz, 0.25)
    if "--dialogos" in sys.argv[1:]:
        _dialogos(raiz)
    if com_vistas:
        for chave in ("cargas", "fleet", "live", "conquistas", "plan"):
            try:
                app._set_view(chave)
                _pump(raiz, 0.15)
                _amostra(raiz, chave)
            except Exception as exc:
                print("  !! vista %s: %s" % (chave, exc))
    return raiz, app, tmp


def _dialogos(raiz):
    """Abre (retirado) o seletor de mapa e mede as cores da caixa."""
    from busroute.data import CITIES
    from ui import mapdialog

    caixa = None
    try:
        caixa = mapdialog.MapPicker(raiz, CITIES, current=CITIES[0]["id"], multi=True)
        caixa.withdraw()      # antes de qualquer update: nunca aparece
        _pump(raiz, 0.15)
        _amostra(caixa, "mapdialog")
    except Exception as exc:
        print("  !! mapdialog: %s" % exc)
    finally:
        if caixa is not None:
            try:
                caixa.destroy()
            except Exception:
                pass


def _pump(raiz, segundos):
    fim = time.time() + segundos
    while time.time() < fim:
        raiz.update()
        time.sleep(0.01)


def _cor(w, opcao):
    try:
        return str(w.cget(opcao))
    except Exception:
        return ""


def _texto(w):
    for opcao in ("text", "title"):
        valor = _cor(w, opcao)
        if valor:
            return valor.replace("\n", " ")[:34]
    return ""


def _todas(raiz):
    fila = [raiz]
    while fila:
        w = fila.pop(0)
        yield w
        try:
            fila.extend(w.winfo_children())
        except Exception:
            pass


def _amostra(raiz, titulo, limite=90):
    from ui.basemap import BG as MAPA_BG

    print("\n-- %s" % titulo)
    vistos = 0
    avisos = []
    claro = not _theme_escuro()
    for w in _todas(raiz):
        bg = _cor(w, "bg")
        fg = _cor(w, "fg")
        if not bg and not fg:
            continue
        if w.winfo_class() == "Canvas" and bg.lower() == MAPA_BG.lower():
            continue          # mapa: paleta propria em todos os temas
        if bg.lower() in NATIVAS or fg.lower() in NATIVAS:
            avisos.append("%s bg=%s fg=%s" % (w.winfo_class(), bg, fg))
        if claro and bg.lower() in ("#000000", "#070b11", "#05080c"):
            avisos.append("%s fundo escuro no tema claro: %s" % (w.winfo_class(), bg))
        if vistos < limite:
            nome = w.winfo_class()
            txt = _texto(w)
            print("  %-11s bg=%-9s fg=%-9s %s" % (nome, bg or "-", fg or "-", txt))
            vistos += 1
    print("  ... %d widgets com cor (amostra de %d)" % (sum(1 for _ in _todas(raiz)), limite))
    if avisos:
        print("  SUSPEITOS:" if claro else "  notas:")
        for a in avisos[:12]:
            print("    - " + a)
    else:
        print("  sem cores nativas nem caixas pretas")


def _theme_escuro():
    from ui import theme
    return theme.is_dark()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    tema = next((a for a in argv if not a.startswith("-")), "aurora")
    com_vistas = "--vistas" in argv
    from ui import theme
    if tema not in theme.THEMES:
        print("tema desconhecido: %s (usa um de %s)" % (tema, ", ".join(theme.ORDER)))
        return 2
    raiz, app, tmp = _app(tema, com_vistas)
    try:
        print("tema %s (%s), janela %sx%s (withdrawn)"
              % (theme.CURRENT, "escuro" if theme.is_dark() else "claro",
                 raiz.winfo_width(), raiz.winfo_height()))
        _amostra(raiz, "vista " + (app.view or "plan"))
    finally:
        app._running = False
        try:
            app._parar()
        except Exception:
            pass
        try:
            raiz.destroy()
        except Exception:
            pass
        tmp.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
