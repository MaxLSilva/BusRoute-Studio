"""Pequenos utilitarios Win32 para a janela nativa."""
from __future__ import annotations

import ctypes

GA_ROOT = 2
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x20
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2


def _oxy():
    try:
        u = ctypes.windll.user32
        u.GetAncestor.restype = ctypes.c_void_p
        u.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        u.GetWindowLongW.restype = ctypes.c_long
        u.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        u.SetWindowLongW.restype = ctypes.c_long
        u.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
        return u
    except Exception:
        return None


def root_hwnd(window):
    try:
        u = _oxy()
        if not u:
            return None
        hwnd = u.GetAncestor(ctypes.c_void_p(window.winfo_id()), GA_ROOT)
        return hwnd or window.winfo_id()
    except Exception:
        return None


def dark_title(window):
    """Barra de titulo escura + cantos arredondados (Windows 11)."""
    hwnd = root_hwnd(window)
    if not hwnd:
        return
    try:
        value = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass
    try:
        pref = ctypes.c_int(DWMWCP_ROUND)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:
        pass




# ------------------------------------------------- explorador de ficheiros
# IFileOpenDialog (COM) em vez do tkinter.filedialog: abre na pasta certa
# mesmo com acentos ou espacos no caminho e segue o tema escuro do Windows.
_GUID_ABRIR = (0xDC1C5A9C, 0xE88A, 0x4DDE, (0xA5, 0xA1, 0x60, 0xF8, 0x2A, 0x20, 0xAE, 0xF7))
_GUID_DIALOGO = (0x42F85136, 0xDB7E, 0x439C, (0x85, 0xF1, 0xE4, 0x07, 0x5D, 0x13, 0x5F, 0xC8))
_FOS_PICKFOLDERS = 0x20
_FOS_FORCEFILESYSTEM = 0x40
_FOS_PATHMUSTEXIST = 0x800
_SIGDN_FILESYSPATH = 0x80058000


class _Guid(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def de(cls, partes):
        d1, d2, d3, resto = partes
        return cls(d1, d2, d3, (ctypes.c_ubyte * 8)(*resto))


class _Ponteiro(ctypes.c_void_p):
    """Ponteiro COM; ``release`` chama IUnknown::Release."""

    def _soltar(self, indice):
        try:
            tabela = ctypes.cast(self, ctypes.POINTER(ctypes.c_void_p)).contents.value
            enderecos = ctypes.cast(tabela, ctypes.POINTER(ctypes.c_void_p))
            funcao = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(enderecos[indice])
            funcao(self)
        except Exception:
            pass
        self.value = None

    def release(self):
        if self.value:
            self._soltar(2)

    def __del__(self):
        self.release()


def _metodo(ponteiro, indice, tipos, argumentos):
    """Chama o metodo ``indice`` da vtable COM (0..2 são IUnknown)."""
    tabela = ctypes.cast(ponteiro, ctypes.POINTER(ctypes.c_void_p)).contents.value
    enderecos = ctypes.cast(tabela, ctypes.POINTER(ctypes.c_void_p))
    funcao = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *tipos)(enderecos[indice])
    resultado = funcao(ctypes.c_void_p(ponteiro.value), *argumentos)
    if resultado < 0:
        raise OSError("COM 0x%08X no metodo %d" % (resultado & 0xFFFFFFFF, indice))
    return resultado


def _criar_objeto(ole32, clsid, iid, saida):
    """Instancia um objeto COM pela class factory.

    ``CoCreateInstance`` recusa o IFileOpenDialog com E_NOINTERFACE neste
    Python, mas ``CoGetClassObject`` + ``IClassFactory::CreateInstance``
    funciona e e o caminho que o proprio Windows usa.
    """
    ole32.CoCreateInstance.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.c_ulong, ctypes.c_void_p]
    ole32.CoCreateInstance.restype = ctypes.c_long
    ole32.CoGetClassObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong,
                                       ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.c_void_p]
    ole32.CoGetClassObject.restype = ctypes.c_long
    classe = _Guid.de(clsid)
    interface = _Guid.de(iid)
    fabrica = _Ponteiro()
    erro = ole32.CoCreateInstance(ctypes.byref(classe), None, 1, ctypes.byref(saida))
    if erro >= 0 and saida.value:
        return
    # IID_IClassFactory (00000001-0000-0000-C000-000000000046)
    tipo = _Guid(0x00000001, 0, 0, (ctypes.c_ubyte * 8)(0xC0, 0, 0, 0, 0, 0, 0, 0x46))
    erro = ole32.CoGetClassObject(ctypes.byref(classe), 0x17, None,
                                  ctypes.byref(tipo), ctypes.byref(fabrica))
    if erro < 0:
        raise OSError("CoGetClassObject 0x%08X" % (erro & 0xFFFFFFFF))
    try:
        _metodo(fabrica, 3, [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p],
                [None, ctypes.byref(interface), ctypes.byref(saida)])
    finally:
        fabrica.release()


def _escolher_pasta_com(janela, titulo, inicial=""):
    """IFileOpenDialog em modo FOS_PICKFOLDERS (bloqueia até o OK/Cancelar)."""
    ole32 = ctypes.windll.ole32
    ole32.CoInitialize(None)
    dialog = _Ponteiro()
    item = _Ponteiro()
    try:
        _criar_objeto(ole32, _GUID_ABRIR, _GUID_DIALOGO, dialog)
        _metodo(dialog, 3, [ctypes.c_wchar_p], [titulo])           # SetTitle
        opcoes = ctypes.c_uint()
        _metodo(dialog, 10, [ctypes.POINTER(ctypes.c_uint)],        # GetOptions
                [ctypes.byref(opcoes)])
        _metodo(dialog, 9, [ctypes.c_uint],                        # SetOptions
                [opcoes.value | _FOS_PICKFOLDERS | _FOS_FORCEFILESYSTEM
                 | _FOS_PATHMUSTEXIST])
        if inicial:
            _metodo(dialog, 13, [ctypes.c_wchar_p], [inicial])     # SetFolder
        hwnd = root_hwnd(janela) if janela is not None else None
        _metodo(dialog, 17, [ctypes.c_void_p], [hwnd])             # Show
        _metodo(dialog, 20, [ctypes.POINTER(_Ponteiro)],           # GetResult
                [ctypes.byref(item)])
        texto = ctypes.c_wchar_p()
        _metodo(item, 5, [ctypes.c_uint, ctypes.POINTER(ctypes.c_wchar_p)],
                [_SIGDN_FILESYSPATH, ctypes.byref(texto)])         # GetDisplayName
        saida = texto.value or ""
        ole32.CoTaskMemFree(texto)
        return saida or None
    finally:
        item.release()
        dialog.release()
        ole32.CoUninitialize()


def escolher_pasta(janela, titulo, inicial=""):
    """Explorador de ficheiros para escolher uma pasta.

    Devolve o caminho ou None se o utilizador cancelar. Se o COM falhar, cai
    no dialogo do Tk para a funcao nunca ficar morta.
    """
    try:
        return _escolher_pasta_com(janela, titulo, inicial)
    except Exception:
        pass
    try:
        from tkinter import filedialog
        return filedialog.askdirectory(parent=janela, title=titulo,
                                       initialdir=inicial or None) or None
    except Exception:
        return None

def set_click_through(window, enabled):
    hwnd = root_hwnd(window.winfo_toplevel())
    try:
        u = _oxy()
        style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style = style | WS_EX_TRANSPARENT if enabled else style & ~WS_EX_TRANSPARENT
        u.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    except Exception:
        pass
