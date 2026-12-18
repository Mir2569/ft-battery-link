# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['run.py'],
    pathex=['src'],
    binaries=[],
    datas=[
        ('src/ft_battery_link/data', 'ft_battery_link/data'),
        ('src/ft_battery_link/assets', 'ft_battery_link/assets'),
    ],
    hiddenimports=['six', 'six.moves', 'websockets.asyncio.client'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['pystray'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [('B', None, 'OPTION')],
    name='ft-battery-link',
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
    icon='src/ft_battery_link/assets/app_icon.ico',
)
