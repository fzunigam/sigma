# Builds dist\Sigma\Sigma.exe.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/build_windows_app.ps1
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Static = Join-Path $Root 'src\sigma\web\static'
$Logo = Join-Path $Root 'web\public\logo.png'
$Python = if (Get-Command python -ErrorAction SilentlyContinue) { 'python' } else { 'py' }

Write-Host '==> 1/3  Interfaz'
if (Get-Command npm -ErrorAction SilentlyContinue) {
    Push-Location (Join-Path $Root 'web')
    try {
        if (-not (Test-Path 'node_modules')) {
            npm install
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        }
        npm run build
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } finally {
        Pop-Location
    }
} else {
    Write-Host '    npm no encontrado; se usará el build existente.'
}

if (-not (Test-Path (Join-Path $Static 'index.html'))) {
    Write-Error "Falta $Static\index.html. Compila la interfaz con 'cd web && npm run build'."
    exit 1
}

Write-Host '==> 2/3  Icono'
if (Test-Path $Logo) {
    New-Item -ItemType Directory -Force -Path (Join-Path $Root 'build') | Out-Null
    & $Python -c "from pathlib import Path; from PIL import Image; img = Image.open(Path('web/public/logo.png')).convert('RGBA'); img.save(Path('build/logo.ico'), format='ICO', sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
    Write-Host '    logo.png no encontrado; se usará el icono por defecto.'
}

Write-Host '==> 3/3  Empaquetado'
& $Python -m PyInstaller --noconfirm --clean Sigma.spec
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$Exe = Join-Path $Root 'dist\Sigma\Sigma.exe'
if (-not (Test-Path $Exe)) {
    Write-Error "No se generó $Exe."
    exit 1
}

$Bytes = (Get-ChildItem -Recurse -File (Join-Path $Root 'dist\Sigma') | Measure-Object -Property Length -Sum).Sum
$MB = [math]::Round($Bytes / 1MB, 1)
Write-Host ''
Write-Host "Listo: dist\Sigma\Sigma.exe ($MB MB)"

$Iscc = Get-Command iscc -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
if (-not $Iscc) {
    $DefaultIscc = 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
    if (Test-Path $DefaultIscc) { $Iscc = $DefaultIscc }
}
if ($Iscc) {
    $VersionFile = Join-Path $Root 'dist\Sigma\_internal\VERSION'
    $AppVersion = (Get-Content $VersionFile -Raw).Trim()
    & $Iscc "/DMyAppVersion=$AppVersion" (Join-Path $Root 'scripts\sigma.iss')
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host "Instalador listo: dist\Sigma-Setup.exe"
}
