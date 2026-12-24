@echo off
rem Installs SkyDeck on first use, then starts it. Options are passed on, for
rem example: start.bat --mock
setlocal
cd /d "%~dp0"
title SkyDeck

if exist ".venv\Scripts\python.exe" goto installed
echo Setting up SkyDeck. This happens only once and needs internet.
py -3 -m venv .venv 2>nul || python -m venv .venv
if errorlevel 1 (
    echo.
    echo Python was not found. Install it from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH". Then start this file again.
    pause
    exit /b 1
)

:installed
rem Reinstall when the list of requirements has changed since the last start.
fc /b pyproject.toml ".venv\installed.toml" >nul 2>&1
if not errorlevel 1 goto run
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --timeout 60 --retries 8 -q -e .
if errorlevel 1 (
    echo.
    echo The installation failed. Check your internet connection and try again.
    pause
    exit /b 1
)
copy /y pyproject.toml ".venv\installed.toml" >nul

:run
".venv\Scripts\python.exe" -m skydeck --open %*
if errorlevel 1 pause
