@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
    echo No se encontro Python. Instalalo desde python.org marcando "Add Python to PATH".
    pause
    exit /b 1
)
python construir.py
pause
