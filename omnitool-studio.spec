# -*- mode: python ; coding: utf-8 -*-
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None
exe_icon = 'resources/icon.ico' if sys.platform == 'win32' else None

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=[],
    datas=[('resources', 'resources')] + collect_data_files('docx'),
    hiddenimports=[
        'PIL._tkinter_finder',
        'PySide6.QtSvg',
        'PySide6.QtMultimedia',
        'PySide6.QtMultimediaWidgets',
        'cv2',
        'pydub',
        'imageio',
        'pdf2image',
        'qrcode.image.svg',
        'mutagen.mp3',
        'mutagen.flac',
        'mutagen.mp4',
        'mutagen.oggvorbis',
        'mutagen.id3',
        'mutagen.easyid3',
        'sounddevice',
        'soundfile',
        'py7zr',
        'pypdf',
        'pymupdf',
        'fitz',
        'pdf2docx',
        'docx',
        'fontTools',
        'fire',
        'pytesseract',
        'magic',
        'send2trash',
    ] + collect_submodules('pdf2docx'),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'pytest',
        'pytestqt',
        'ruff',
        'PyInstaller',
    ],
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='OmniToolStudio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=exe_icon,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='OmniToolStudio',
)
