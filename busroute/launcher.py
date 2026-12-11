"""Arranque do ETS2 a partir do estúdio: TruckersMP, jogo normal ou HaulMP.

A deteção é feita toda em Python, sem pedir nada ao utilizador:

* TruckersMP — launcher instalado (registo de desinstalação, pastas conhecidas
  e a versão ``app-x.y.z`` mais recente) e respetivo processo;
* ETS2 normal — pasta do jogo e Steam (``-applaunch 227300``) e o processo
  ``eurotrucks2.exe``;
* HaulMP — cliente/atualizador instalado e respetivo processo.

O módulo não conhece Tk: devolve dicionários e ``(ok, mensagem)`` para a
interface só ter de mostrar o resultado.
"""
from __future__ import annotations

import glob
import os
import subprocess
import time

from . import ets2

ETS2_APPID = "227300"
GAME_EXE = "eurotrucks2.exe"
TMP_EXE = "truckersmp-launcher.exe"
HAUL_EXES = ("haulmp.launcher.exe", "haulmp.exe", "haulmp.tablet.exe")

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_proc_cache = {"stamp": 0.0, "names": frozenset()}


# --------------------------------------------------------------- processos
def _snapshot_names():
    """Nomes dos processos pela API do Windows (Toolhelp; ~3 ms).

    ``tasklist`` demora entre 0,6 e 1,2 s numa máquina carregada — abrir o
    diálogo de arranque pagava esse tempo só para saber se o jogo já corre.
    """
    try:
        import ctypes
        from ctypes import wintypes
    except ImportError:                                   # pragma: no cover
        return None
    if os.name != "nt":
        return None

    class ENTRADA(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        criar = k32.CreateToolhelp32Snapshot
        criar.argtypes = [wintypes.DWORD, wintypes.DWORD]
        criar.restype = wintypes.HANDLE
        primeiro = k32.Process32FirstW
        proximo = k32.Process32NextW
        for funcao in (primeiro, proximo):
            funcao.argtypes = [wintypes.HANDLE, ctypes.POINTER(ENTRADA)]
            funcao.restype = wintypes.BOOL
        fechar = k32.CloseHandle
        fechar.argtypes = [wintypes.HANDLE]
        fechar.restype = wintypes.BOOL
    except (AttributeError, OSError):                      # pragma: no cover
        return None

    TH32CS_SNAPPROCESS = 0x00000002
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    snap = criar(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return None
    nomes = set()
    try:
        entrada = ENTRADA()
        entrada.dwSize = ctypes.sizeof(ENTRADA)
        if primeiro(snap, ctypes.byref(entrada)):
            while True:
                nomes.add(entrada.szExeFile.lower())
                if not proximo(snap, ctypes.byref(entrada)):
                    break
    finally:
        fechar(snap)
    return frozenset(nomes)


def _tasklist_names():
    try:
        saida = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=8,
            creationflags=_CREATE_NO_WINDOW,
        ).stdout
        return frozenset(
            linha.split(",", 1)[0].strip().strip('"').lower()
            for linha in saida.splitlines() if linha.strip()
        )
    except (OSError, subprocess.SubprocessError):
        return frozenset()


def running_processes(ttl=2.5):
    """Nomes (minúsculos) dos processos a correr, com cache curta."""
    agora = time.monotonic()
    if agora - _proc_cache["stamp"] < ttl:
        return _proc_cache["names"]
    nomes = _snapshot_names()
    if nomes is None:
        nomes = _tasklist_names()
    _proc_cache["stamp"] = agora
    _proc_cache["names"] = nomes
    return nomes


def _is_file(path):
    return bool(path) and os.path.isfile(path)


# ---------------------------------------------------------------- registo
def uninstall_entries():
    """Pares ``(DisplayName, InstallLocation)`` do registo de desinstalação."""
    saida = []
    try:
        import winreg
    except ImportError:                                  # pragma: no cover
        return saida
    chaves = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    for raiz, caminho in chaves:
        try:
            chave = winreg.OpenKey(raiz, caminho, 0, winreg.KEY_READ)
        except OSError:
            continue
        with chave:
            try:
                total = winreg.QueryInfoKey(chave)[0]
            except OSError:
                total = 0
            for i in range(total):
                try:
                    nome = winreg.EnumKey(chave, i)
                    sub = winreg.OpenKey(chave, nome)
                except OSError:
                    break
                with sub:
                    def valor(campo):
                        try:
                            return winreg.QueryValueEx(sub, campo)[0]
                        except OSError:
                            return ""
                    rotulo = str(valor("DisplayName") or "")
                    pasta = str(valor("InstallLocation") or "")
                    if rotulo:
                        saida.append((rotulo, pasta))
    return saida


# ----------------------------------------------------------- localizações
def _env(env):
    return os.environ if env is None else env


def _candidatos_tmp(env, registo):
    e = _env(env)
    base = e.get("LOCALAPPDATA") or ""
    saida = []
    for rotulo, pasta in registo:
        if pasta and "truckersmp" in rotulo.lower():
            saida.append(os.path.join(pasta, "TruckersMP-Launcher.exe"))
    saida.append(os.path.join(base, "TruckersMP", "TruckersMP-Launcher.exe"))
    saida.append(os.path.join(base, "Programs", "TruckersMP", "TruckersMP-Launcher.exe"))
    for chave in ("PROGRAMFILES", "PROGRAMFILES(X86)"):
        raiz = e.get(chave)
        if raiz:
            saida.append(os.path.join(raiz, "TruckersMP", "TruckersMP-Launcher.exe"))
    # atualizações do Squirrel deixam a versão em app-x.y.z; o stub da raiz
    # pode faltar numa instalação reparada
    for padrao in (os.path.join(base, "TruckersMP", "app-*", "TruckersMP-Launcher.exe"),
                   os.path.join(base, "Programs", "TruckersMP", "app-*", "TruckersMP-Launcher.exe")):
        saida += sorted(glob.glob(padrao), reverse=True)
    return saida


def _candidatos_haul(env, registo):
    e = _env(env)
    base = e.get("LOCALAPPDATA") or ""
    saida = []
    for rotulo, pasta in registo:
        if pasta and "haulmp" in rotulo.lower():
            saida.append(os.path.join(pasta, "HaulMP.exe"))
    saida.append(os.path.join(base, "HaulMP", "HaulMP.exe"))
    saida.append(os.path.join(base, "Programs", "HaulMP", "HaulMP.exe"))
    for chave in ("PROGRAMFILES", "PROGRAMFILES(X86)"):
        raiz = e.get(chave)
        if raiz:
            saida.append(os.path.join(raiz, "HaulMP", "HaulMP.exe"))
    # se o atualizador não estiver presente, o launcher da versão instalada
    # abre na mesma o HaulMP
    for padrao in (os.path.join(base, "HaulMP", "Client", "versions", "*", "launcher",
                                "HaulMP.Launcher.exe"),
                   os.path.join(base, "HaulMP", "Client", "versions", "*", "build", "tablet",
                                "HaulMP.Tablet.exe")):
        saida += sorted(glob.glob(padrao), reverse=True)
    return saida


def _primeiro_existente(candidatos, existe=_is_file):
    vistos = set()
    for caminho in candidatos:
        if not caminho:
            continue
        caminho = os.path.normpath(caminho)
        chave = caminho.lower()
        if chave in vistos:
            continue
        vistos.add(chave)
        if existe(caminho):
            return caminho
    return None


def truckersmp_path(env=None, registo=None, existe=None):
    registo = uninstall_entries() if registo is None else registo
    return _primeiro_existente(_candidatos_tmp(env, registo), existe or _is_file)


def haulmp_path(env=None, registo=None, existe=None):
    registo = uninstall_entries() if registo is None else registo
    return _primeiro_existente(_candidatos_haul(env, registo), existe or _is_file)


# ---------------------------------------------------------------- deteção
_UNSET = object()


def detect(env=None, registo=None, processos=None, game=_UNSET, steam=_UNSET,
           existe=None):
    """Estado dos três arranques, pronto a mostrar na interface.

    Devolve ``{modo: {"ok", "path", "running", "hint", ...}}``. ``game``,
    ``steam``, ``registo``, ``processos`` e ``existe`` existem para os testes
    não tocarem no disco, no registo nem no sistema de processos.
    """
    if processos is None:
        processos = running_processes()
    nomes = frozenset(str(n).lower() for n in processos)
    registo = uninstall_entries() if registo is None else registo
    existe = existe or _is_file
    steam = ets2.find_steam() if steam is _UNSET else steam
    jogo = ets2.find_game(steam) if game is _UNSET else game
    tmp = truckersmp_path(env, registo, existe)
    haul = haulmp_path(env, registo, existe)
    return {
        "truckersmp": {
            "ok": bool(tmp),
            "path": tmp,
            "running": TMP_EXE in nomes,
            "game_running": GAME_EXE in nomes,
            "hint": tmp or "launcher não encontrado",
        },
        "normal": {
            "ok": bool(jogo or steam),
            "path": os.path.join(jogo, "bin", "win_x64", GAME_EXE) if jogo else None,
            "running": GAME_EXE in nomes,
            "game_running": GAME_EXE in nomes,
            "steam": steam,
            "hint": ("ETS2 em " + jogo) if jogo else (
                "Steam encontrado" if steam else "ETS2 não instalado"),
        },
        "haulmp": {
            "ok": bool(haul),
            "path": haul,
            "running": any(n in nomes for n in HAUL_EXES),
            "hint": haul or "cliente não encontrado",
        },
    }


# ----------------------------------------------------------------- arranque
def _spawn(args, cwd=None):
    """Arranca um processo sem consola e sem ficar à espera dele."""
    subprocess.Popen(
        args, cwd=cwd, close_fds=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=_CREATE_NO_WINDOW,
    )


def _cwd_tmp(path):
    """O launcher do TruckersMP espera a pasta da versão (como o atalho)."""
    raiz = os.path.dirname(path)
    versoes = sorted(glob.glob(os.path.join(raiz, "app-*")), reverse=True)
    return versoes[0] if versoes else raiz


def launch(mode, info=None, spawn=_spawn):
    """Abre o modo pedido. Devolve ``(ok, mensagem)`` para um toast."""
    info = detect() if info is None else info
    if mode not in ("truckersmp", "normal", "haulmp"):
        return False, "Arranque desconhecido."
    estado = info.get(mode) or {}
    if not estado.get("ok"):
        return False, {
            "truckersmp": "O TruckersMP não está instalado nesta máquina.",
            "normal": "O ETS2 não está instalado e não encontrei o Steam nesta máquina.",
            "haulmp": "O HaulMP não está instalado nesta máquina.",
        }[mode]
    if estado.get("running") or (mode == "truckersmp" and estado.get("game_running")):
        return False, {
            "truckersmp": ("O TruckersMP já está aberto." if not estado.get("game_running")
                           else "O ETS2 já está aberto. Fecha-o antes de entrar no TruckersMP."),
            "normal": "O ETS2 já está aberto.",
            "haulmp": "O HaulMP já está aberto.",
        }[mode]

    try:
        if mode == "truckersmp":
            caminho = estado["path"]
            spawn([caminho], cwd=_cwd_tmp(caminho))
            return True, "TruckersMP a arrancar. Inicia sessão e clica em «Jogar»."
        if mode == "normal":
            steam = estado.get("steam")
            if steam:
                exe = os.path.join(steam, "steam.exe")
                if os.path.isfile(exe):
                    spawn([exe, "-applaunch", ETS2_APPID])
                else:
                    os.startfile("steam://rungameid/" + ETS2_APPID)   # noqa: S606
            else:
                os.startfile("steam://rungameid/" + ETS2_APPID)       # noqa: S606
            return True, "ETS2 a arrancar pela Steam."
        spawn([estado["path"]], cwd=os.path.dirname(estado["path"]))
        return True, "HaulMP a abrir."
    except OSError as exc:
        return False, "Não consegui arrancar: %s" % exc


def modes():
    """Opções para o diálogo, pela ordem em que aparecem."""
    return ("truckersmp", "normal", "haulmp")


def mode_label(mode):
    return {"truckersmp": "TruckersMP", "normal": "ETS2 normal",
            "haulmp": "HaulMP"}.get(mode, mode)


def state_text(mode, estado):
    """Texto curto do estado de um modo, para a coluna direita do diálogo."""
    if not estado.get("ok"):
        return "em falta"
    if estado.get("running"):
        return "launcher aberto" if mode == "truckersmp" else "a correr"
    if mode == "truckersmp" and estado.get("game_running"):
        return "ETS2 aberto"
    return "pronto"


if __name__ == "__main__":                              # pragma: no cover
    for chave, dados in detect().items():
        print(chave, dados)
