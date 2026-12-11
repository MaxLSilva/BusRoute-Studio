# -*- mode: python ; coding: utf-8 -*-
"""Receita do executavel do BusRoute Studio:  python -m PyInstaller busroute.spec"""

from PyInstaller.utils.hooks import collect_submodules

hidden = []
# tkinter so e usado no fio principal; o leitor de conquistas reentra no exe.
# httplib/urllib/https vao por importacao dinamica dentro de urllib.request.
for mod in ("urllib.request", "http.client", "ssl", "json", "sqlite3"):
    hidden.append(mod)

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    # o plugin de telemetria viaja com a app e instala-se sozinho no ETS2
    datas=[("assets/busroute.ico", "assets"),
           ("assets/ets2_busser_telemetry.dll", "assets")],
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    # email/NÃO se exclui: urllib.request (HaulMP, tiles) depende dele e o erro
    # só aparece já dentro do executável.
    excludes=["pytest", "pydoc", "doctest", "test", "lib2to3",
              "numpy", "PIL", "setuptools", "pip"],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="BusRoute Studio",
    debug=False,
    strip=False,
    upx=False,
    console=False,          # app de janela: sem consola
    icon="assets/busroute.ico",
    version=None,
)
