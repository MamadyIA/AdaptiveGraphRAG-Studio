@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
if not exist ".venv\Scripts\python.exe" (
    echo Environnement .venv absent. Place ce fichier a la racine du projet existant.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -u studio_launcher.py
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
exit /b %RC%
