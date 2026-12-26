<#
.SYNOPSIS
  Build standalone TOEIC Study Windows app (--onedir + Portable ZIP + optional Inno Setup EXE).
.EXAMPLE
  .\packaging\windows\build_local_windows.ps1 -Variant Full
  .\packaging\windows\build_local_windows.ps1 -Variant Lite
#>
[CmdletBinding()]
param(
  [ValidateSet("Full", "Lite")]
  [string]$Variant = "Full",
  [string]$Version = "1.0.0"
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Push-Location $RepoRoot
try {
  $env:PYTHONUTF8 = "1"
  $env:TOEIC_BUILD_VARIANT = $Variant.ToLowerInvariant()

  Write-Host "==> [1/6] Running unit tests..." -ForegroundColor Cyan
  python -m py_compile web_app.py desktop_app.py toeic_web\bundle_manifest.py packaging\windows\generate_ico.py
  python -m unittest discover -s tests -v

  Write-Host "==> [2/6] Ensuring multi-size Windows icon..." -ForegroundColor Cyan
  python packaging\windows\generate_ico.py

  Write-Host "==> [3/6] Building PyInstaller --onedir bundle ($Variant)..." -ForegroundColor Cyan
  python -m pip install --upgrade pip pyinstaller pywebview pillow
  python -m PyInstaller --clean --noconfirm packaging\windows\toeic_study.spec

  Write-Host "==> [4/6] Running frozen EXE headless smoke test..." -ForegroundColor Cyan
  $DistAppDir = Join-Path $RepoRoot "dist\TOEICStudy"
  $ExePath = Join-Path $DistAppDir "TOEICStudy.exe"
  $SmokeReport = Join-Path $RepoRoot "dist\smoke-report-$($Variant.ToLowerInvariant()).json"
  if (Test-Path $SmokeReport) { Remove-Item $SmokeReport -Force }
  $Proc = Start-Process -FilePath $ExePath -ArgumentList "--smoke-test", "--smoke-report", $SmokeReport -Wait -PassThru
  if (Test-Path $SmokeReport) { Get-Content $SmokeReport }
  if ($Proc.ExitCode -ne 0) {
    throw "Frozen EXE smoke test failed with exit code $($Proc.ExitCode)"
  }

  Write-Host "==> [5/6] Packaging Portable ZIP (with portable.flag)..." -ForegroundColor Cyan
  $PortableFlag = Join-Path $DistAppDir "portable.flag"
  New-Item -ItemType File -Path $PortableFlag -Force | Out-Null

  $Suffix = if ($Variant -eq "Lite") { "-Lite" } else { "" }
  $ZipPath = Join-Path $RepoRoot "dist\TOEICStudy$Suffix-Portable-win64.zip"
  if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
  Compress-Archive -Path $DistAppDir -DestinationPath $ZipPath -CompressionLevel Optimal
  Remove-Item $PortableFlag -Force

  Write-Host "    Portable ZIP: $ZipPath" -ForegroundColor Green

  $Iscc = Get-Command iscc -ErrorAction SilentlyContinue
  if ($null -ne $Iscc) {
    Write-Host "==> [6/6] Compiling Inno Setup installer..." -ForegroundColor Cyan
    & $Iscc.Source "/DMyAppVersion=$Version" "packaging\windows\toeic_study.iss"
  } else {
    Write-Host "==> [6/6] Inno Setup (iscc) not found; skipped .exe installer." -ForegroundColor Yellow
  }
}
finally {
  Pop-Location
}
