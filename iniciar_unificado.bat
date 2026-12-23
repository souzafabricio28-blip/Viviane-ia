@echo off
cd /d "%~dp0"
set PYTHON=C:\Users\souza\AppData\Local\Python\pythoncore-3.14-64\python.exe
if not exist "%PYTHON%" set PYTHON=python

echo ============================================
echo   VIVIANE + JARVIS HUD  (projeto unificado)
echo   TV box + PC + agenda + voz
echo ============================================

for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8765 ^| findstr LISTENING') do taskkill /F /PID %%a >nul 2>&1
timeout /t 1 /nobreak >nul

start "Viviane-JARVIS" /MIN "%PYTHON%" "%~dp0jarvis\server.py"
timeout /t 3 /nobreak >nul

start "" http://127.0.0.1:8765/
echo.
echo HUD: http://127.0.0.1:8765/
echo Espaco = voz | / = digitar | TV box via Viviane
echo.
pause
