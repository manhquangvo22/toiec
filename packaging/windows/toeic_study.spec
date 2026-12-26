# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller --onedir spec for TOEIC Study Windows Desktop App.

Environment variables:
  TOEIC_BUILD_VARIANT=full (default, ~85 MB incl. PDFs & all ETS JSON packs)
                    | lite (~38 MB, includes all ETS JSON packs, excludes sources/*.pdf)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from toeic_web.bundle_manifest import collect_pyinstaller_datas

VARIANT = os.environ.get("TOEIC_BUILD_VARIANT", "full").strip().lower()
datas: list[tuple[str, str]] = collect_pyinstaller_datas(ROOT, variant=VARIANT)

icon_path = ROOT / "toeic_web" / "static" / "icon.ico"

a = Analysis(
    [str(ROOT / "desktop_app.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "toeic_ota_loader",
        "toeic_web.analytics",
        "toeic_web.audio_bank",
        "toeic_web.backup",
        "toeic_web.cloud_sync",
        "toeic_web.markdown_render",
        "toeic_web.ota_updater",
        "toeic_web.parser",
        "toeic_web.runtime_paths",
        "toeic_web.server",
        "toeic_web.sr_bridge",
        "toeic_web.sr_engine",
        "toeic_web.translator",
        "toeic_web.vocab",
        "webview",
        "webview.platforms.edgechromium",
        "webview.platforms.winforms",
        "clr",
        "pythonnet",
        "bottle",
        "proxy_tools",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "pandas", "pytest", "scipy"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TOEICStudy",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    icon=str(icon_path) if icon_path.is_file() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="TOEICStudy",
)
