@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul 2>&1

REM Resolve repository root (works whether run from repo root or packaging\windows\)
set "SCRIPT_DIR=%~dp0"
if exist "%SCRIPT_DIR%desktop_app.py" (
  set "APP_ROOT=%SCRIPT_DIR%"
) else if exist "%SCRIPT_DIR%..\..\desktop_app.py" (
  for %%I in ("%SCRIPT_DIR%..\..") do set "APP_ROOT=%%~fI\"
) else (
  echo [ERROR] Could not locate desktop_app.py next to this script.
  pause
  exit /b 1
)

set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
if "%TOEIC_DATA_DIR%"=="" (
  set "TOEIC_DATA_DIR=%APP_ROOT%data"
)

REM Locate Python runtime: bundled portable runtime -> py launcher -> python on PATH
set "PY_CMD="
if exist "%APP_ROOT%runtime\python\python.exe" (
  set "PY_CMD=%APP_ROOT%runtime\python\python.exe"
) else (
  where py >nul 2>&1
  if !errorlevel! equ 0 (
    set "PY_CMD=py -3"
  ) else (
    where python >nul 2>&1
    if !errorlevel! equ 0 (
      set "PY_CMD=python"
    )
  )
)

if "%PY_CMD%"=="" (
  echo [ERROR] Python 3.12+ not found. Please install Python 3 from https://www.python.org/downloads/
  echo         or use the standalone TOEICStudy-Setup-win64.exe / TOEICStudy-Portable-win64.zip release.
  pause
  exit /b 1
)

pushd "%APP_ROOT%"
%PY_CMD% desktop_app.py --data-dir "%TOEIC_DATA_DIR%" %*
set "EXIT_CODE=%errorlevel%"
popd
exit /b %EXIT_CODE%
