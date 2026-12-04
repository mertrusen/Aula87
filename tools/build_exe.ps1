# Aula87.exe paketi: arayüzü derler, PyInstaller ile dist\Aula87 klasörünü ve dağıtım zip'ini üretir.
#   .\tools\build_exe.ps1
# Çıktı: dist\Aula87\Aula87.exe (klasörün tamamı gerekli) ve dist\Aula87-<sürüm>-win64.zip
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
try {
    $py = Join-Path $root ".venv\Scripts\python.exe"
    npm --prefix frontend run build
    if ($LASTEXITCODE) { throw "arayüz derlenemedi" }
    & $py -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller tools\aula87.spec
    if ($LASTEXITCODE) { throw "PyInstaller başarısız" }
    $version = (& $py -c "import sys; sys.path.insert(0, 'backend'); import aula87; print(aula87.__version__)").Trim()
    $zip = "dist\Aula87-$version-win64.zip"
    if (Test-Path $zip) { Remove-Item $zip }
    # Python'un zipfile'ı: girişler "Aula87/..." biçiminde, ileri eğik çizgiyle
    & $py -m zipfile -c $zip dist\Aula87
    if ($LASTEXITCODE) { throw "zip oluşturulamadı" }
    "hazır: dist\Aula87\Aula87.exe ve $zip ({0:N1} MB)" -f ((Get-Item $zip).Length / 1MB)
}
finally {
    Pop-Location
}
