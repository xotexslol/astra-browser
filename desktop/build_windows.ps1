# Локальная сборка AstraBrowser.exe (Windows, PowerShell)
# Требования: Python 3.10+ (нужен пакет PySide6 с QtWebEngine), интернет для pip.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = if ($env:ASTRA_PYTHON) { $env:ASTRA_PYTHON } else { "python" }

& $py -m pip install --disable-pip-version-check -r (Join-Path $root "desktop\requirements.txt")
& $py (Join-Path $root "tools\make_icon.py")

Push-Location (Join-Path $root "desktop")
try {
    & $py -m PyInstaller --noconfirm --clean --distpath (Join-Path $root "dist\windows") --workpath (Join-Path $root "build\pyinstaller") astra.spec
} finally {
    Pop-Location
}

$exe = Join-Path $root "dist\windows\AstraBrowser.exe"
if (-not (Test-Path $exe)) { throw "Сборка не удалась: $exe не найден" }
Write-Host "Готово:" $exe ((Get-Item $exe).Length / 1MB).ToString("0.0") "МБ"
