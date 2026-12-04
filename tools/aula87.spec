# PyInstaller: Aula87.exe (onedir, konsolsuz, UPX yok). Doğrudan değil, .\tools\build_exe.ps1 ile çalıştır
# (önce arayüzü derler, sonunda zip'i yapar).
import re
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo)

ROOT = Path(SPECPATH).parent
BACKEND = ROOT / "backend"
RES = BACKEND / "aula87" / "resources"
if not (RES / "ui_dist" / "index.html").exists():
    raise SystemExit("arayüz derlenmemiş: npm --prefix frontend run build")

VERSION = re.search(r'__version__\s*=\s*"([^"]+)"', (BACKEND / "aula87" / "__init__.py").read_text("utf-8")).group(1)
nums = tuple(int(x) for x in VERSION.split(".")) + (0,) * (4 - len(VERSION.split(".")))

version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=nums, prodvers=nums),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("FileDescription", "Aula87"),
            StringStruct("ProductName", "Aula87"),
            StringStruct("FileVersion", VERSION),
            StringStruct("ProductVersion", VERSION),
            StringStruct("OriginalFilename", "Aula87.exe"),
            StringStruct("InternalName", "Aula87"),
            StringStruct("Comments", "Lighting app for AULA F87 keyboards (unofficial)"),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
    ],
)

a = Analysis(
    [str(ROOT / "tools" / "aula87_entry.py")],
    pathex=[str(BACKEND)],
    datas=[(str(RES), "aula87/resources")],          # paths.resource(): _MEIPASS/aula87/resources
    hiddenimports=["pystray._win32"],
    excludes=["tkinter", "pytest", "_pytest", "IPython", "matplotlib"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Aula87",
    icon=str(RES / "icons" / "aula87.ico"),
    version=version_info,
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Aula87", upx=False)
