# -*- mode: python ; coding: utf-8 -*-
from importlib.util import find_spec
from pathlib import Path

source = Path(SPECPATH)
engine = Path(find_spec("panda3d").origin).parent
plugins = ("libpandagl.dll", "libp3tinydisplay.dll", "libp3openal_audio.dll", "libp3windisplay.dll")
a = Analysis(
    [str(source / "amberwild.py")],
    pathex=[],
    binaries=[(str(engine / plugin), "panda3d") for plugin in plugins],
    datas=[(str(source / "assets"), "assets")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Amberwild',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[str(source / "assets" / "amberwild.ico")],
)
