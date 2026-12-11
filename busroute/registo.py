r"""Registo de erros do BusRoute Studio (ficheiro de log para diagnostico).

O Windows esconde a consola do executavel: sem isto um erro ficaria invisivel.
Cada falha vai para `%LOCALAPPDATA%\BusRoute Studio\erros.log` (no executavel) ou
para uma pasta temporaria (nos testes), e `relatorio_pendente` guarda a ultima
para a interface poder avisar o utilizador.
"""
from __future__ import annotations

import datetime
import os
import sys
import threading
import traceback

MAX_BYTES = 512 * 1024       # o log e recortado quando passa deste tamanho

_fecho = threading.Lock()
_estado = {"caminho": "", "pendente": ""}


def _pasta():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    pasta = os.path.join(base, "BusRoute Studio")
    try:
        os.makedirs(pasta, exist_ok=True)
        return pasta
    except OSError:
        # pasta de estado protegida: cai para o TEMP
        temporaria = os.path.join(os.environ.get("TEMP") or pasta, "BusRoute Studio")
        try:
            os.makedirs(temporaria, exist_ok=True)
            return temporaria
        except OSError:
            return ""


def caminho():
    """Caminho do ficheiro de log ("" quando não foi possivel abrir)."""
    return _estado["caminho"]


def iniciar(nome="aplicativo"):
    """Abre o log e apanha as excecoes que de outra forma se perderiam."""
    pasta = _pasta()
    if pasta:
        destino = os.path.join(pasta, "erros.log")
        _estado["caminho"] = destino
        _rotativo(destino)
        _escrever("=" * 60)
        _escrever("Arranque do BusRoute Studio (%s) em %s" % (nome, _versao()))

    def apanhar(tipo, valor, rasto):
        registar(valor if valor is not None else tipo,
                 contexto="excecao não tratada", rasto=rasto)

    sys.excepthook = apanhar
    threading.excepthook = lambda args: registar(
        args.exc_value if args.exc_value is not None else args.exc_type,
        contexto="thread %s" % (args.thread.name if args.thread else "?"),
        rasto=traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback),
    )
    try:
        import tkinter

        def erro_tk(_self, _exc, valor, rasto):
            registar(valor, contexto="interface Tk", rasto=rasto)

        tkinter.Tk.report_callback_exception = erro_tk
    except Exception:
        pass
    return _estado["caminho"]


def _rotativo(ficheiro):
    """Guarda o log antigo quando fica demasiado grande."""
    try:
        if os.path.getsize(ficheiro) > MAX_BYTES:
            os.replace(ficheiro, ficheiro + ".1")
    except OSError:
        pass


def _escrever(linha):
    if not _estado["caminho"]:
        return
    with _fecho:
        try:
            with open(_estado["caminho"], "a", encoding="utf-8") as ficheiro:
                ficheiro.write(linha.rstrip() + "\n")
        except OSError:
            pass


def _versao():
    try:
        from . import __version__
        return "v" + __version__
    except Exception:
        return "versao desconhecida"


def _texto_do_rasto(rasto):
    """Aceita uma lista de linhas, uma string ou um objeto de rasto do Tk."""
    if rasto is None:
        return ""
    if isinstance(rasto, str):
        return rasto
    if isinstance(rasto, (list, tuple)):
        return "".join(str(linha) for linha in rasto)
    try:  # o Tk entrega o proprio objeto de rasto
        return "".join(traceback.format_tb(rasto))
    except Exception:
        return str(rasto)


def registar(exc, contexto="", rasto=None, aviso=False):
    """Escreve uma falha no log e guarda-a para a interface a poder mostrar."""
    if isinstance(exc, BaseException):
        texto = "%s: %s" % (type(exc).__name__, exc)
        if rasto is None:
            rasto = traceback.format_exception(type(exc), exc, exc.__traceback__)
    else:
        texto = str(exc)
    rasto = _texto_do_rasto(rasto)
    onde = (" (" + contexto + ")") if contexto else ""
    quando = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _escrever("[%s] %s%s" % (quando, "AVISO" if aviso else "ERRO", onde))
    _escrever(texto)
    for linha in rasto.rstrip().splitlines():
        _escrever("    " + linha)
    if not aviso:
        _estado["pendente"] = texto + onde
    if not _estado["caminho"]:
        try:
            print(texto, file=sys.stderr)
        except Exception:
            pass


def relatorio_pendente():
    """Ultima falha ainda não mostrada na interface ("" depois de vista)."""
    return _estado["pendente"]


def limpar_pendente():
    _estado["pendente"] = ""


def limpar():
    """Apaga o log (para quando o utilizador quer voltar a comecar do zero)."""
    destino = _estado["caminho"]
    if not destino:
        return False
    for alvo in (destino, destino + ".1"):
        try:
            os.remove(alvo)
        except OSError:
            pass
    return True