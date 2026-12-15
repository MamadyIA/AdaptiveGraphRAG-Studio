@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
set "STUDIO_PY=.venv\Scripts\python.exe"
if not exist "%STUDIO_PY%" (
    python -m venv .venv
    if errorlevel 1 goto setup_error
)
fc /b requirements.txt .venv\studio-requirements.txt >nul 2>&1
if errorlevel 1 (
    "%STUDIO_PY%" -m pip --disable-pip-version-check install -r requirements.txt
    if errorlevel 1 goto setup_error
    copy /y requirements.txt .venv\studio-requirements.txt >nul
)
if exist "data\AdaptiveGraphRAG_Studio_Resources.zip" (
    "%STUDIO_PY%" -u studio_launcher.py
) else (
    "%STUDIO_PY%" -u run_dashboard.py --public
)
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
exit /b %RC%

:setup_error
echo Installation interrompue. Verifiez que Python 3.11 ou plus et pip sont disponibles.
pause
exit /b 1
