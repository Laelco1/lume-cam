@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Siga a instalacao no README para preparar o ambiente Python.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" server.py --usb --obs
if errorlevel 1 pause
