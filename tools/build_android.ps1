# Локальная сборка APK (Windows, PowerShell). Требования: JDK 17+ и Android SDK (platforms;android-35, build-tools;35.0.0).
# Если путь к репозиторию содержит не-ASCII символы, android/ временно копируется во временную ASCII-папку.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

$needsMirror = $root -match '[^\x00-\x7F]'
$workRoot = $root
if ($needsMirror) {
    $workRoot = Join-Path $env:TEMP "astra-browser-build"
    if (Test-Path $workRoot) { Remove-Item -Recurse -Force $workRoot }
    New-Item -ItemType Directory -Force -Path $workRoot | Out-Null
    Copy-Item -Recurse -Force (Join-Path $root "android") (Join-Path $workRoot "android")
    Copy-Item -Recurse -Force (Join-Path $root "shared") (Join-Path $workRoot "shared")
}
$androidDir = Join-Path $workRoot "android"
if (-not $env:ANDROID_HOME -and -not (Test-Path (Join-Path $androidDir "local.properties"))) {
    throw "Android SDK не найден: задайте ANDROID_HOME или android/local.properties (sdk.dir=...)"
}

Push-Location $androidDir
try {
    & .\gradlew.bat --no-daemon assembleDebug assembleRelease
    if ($LASTEXITCODE -ne 0) { throw "Gradle завершился с кодом $LASTEXITCODE" }
} finally {
    Pop-Location
}

$outDir = Join-Path $root "dist\android"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
Copy-Item (Join-Path $androidDir "app\build\outputs\apk\release\app-release.apk") (Join-Path $outDir "AstraBrowser.apk") -Force
Copy-Item (Join-Path $androidDir "app\build\outputs\apk\debug\app-debug.apk") (Join-Path $outDir "AstraBrowser-debug.apk") -Force
Get-ChildItem $outDir | Select-Object Name, @{n = "MB"; e = { [math]::Round($_.Length / 1MB, 2) } }
Write-Host "APK собраны в $outDir"
