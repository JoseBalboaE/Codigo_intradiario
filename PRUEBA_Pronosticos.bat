@echo off
setlocal

REM Asegura que E: exista
if not exist E:\ (net use E: \\nas-cen1\DPID /persistent:no)

set "REPO=E:\Aplicaciones\Pronosticos\Productivo_PID\Codigo_intradiario"
set "VENV=%LOCALAPPDATA%\Codigo_intradiario\.venv"

if not exist "%VENV%\Scripts\python.exe" (
  py -m venv "%VENV%"
  "%VENV%\Scripts\python.exe" -m pip install -r "%REPO%\requirements.txt"
)

cd /d "%REPO%"
"%VENV%\Scripts\python.exe" -m src.main --outputs-dir AUTO

pause
endlocal

