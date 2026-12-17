@echo off
setlocal
cd /d "%~dp0app"
title HumanTwin AI demo
echo.
echo  HumanTwin AI demo
echo  -----------------

rem 1) Python and packages (the first run needs internet, about 2 minutes)
set PY=
for %%V in (3.12 3.11) do if not defined PY ( py -%%V -c "import sys" >nul 2>&1 && set PY=py -%%V )
if not defined PY set PY=python
if not exist ".venv\Scripts\python.exe" (
  echo  First run: setting up, please wait...
  %PY% -m venv .venv || (echo  Python 3.12 is needed: https://www.python.org/downloads/ & pause & exit /b 1)
)
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || (echo  Package install failed. Check the internet and try again. & pause & exit /b 1)
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check ladybug==0.23.1 >nul 2>&1

rem 2) Qwen2.5-VL: Colab link, or Enter for Ollama / entering the plate by hand
echo.
if "%HT_VLM_URL%"=="" set /p HT_VLM_URL= Paste the Colab link and press Enter (or just press Enter to skip): 

rem 3) This laptop's Wi-Fi address, for the phones
set IP=
if defined HT_IP set IP=%HT_IP%
if not defined IP for /f "usebackq delims=" %%a in (`powershell -NoProfile -Command "@(Get-NetIPConfiguration).Where({$_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up'})[0].IPv4Address.IPAddress"`) do set IP=%%a
if not defined IP set IP=127.0.0.1

echo.
echo  App (login)         : http://127.0.0.1:8770/m
echo  Demo home + stage   : http://127.0.0.1:8770/?base=http://%IP%:8770
echo  Phones (same Wi-Fi) : http://%IP%:8770/m
echo  Keep this window open. Close it to stop the demo.
echo.
start "" "http://127.0.0.1:8770/m"
cd backend
"..\.venv\Scripts\python.exe" -m uvicorn main:app --host 0.0.0.0 --port 8770 --log-level warning
pause
