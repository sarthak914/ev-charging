@echo off
REM ==========================================================================
REM  ChargeCast: one-click setup and start (Windows)
REM  Double-click this file. The first run takes a few minutes:
REM    1) creates a private Python environment in the .venv folder
REM    2) installs the packages from requirements.txt
REM    3) starts the forecast API (api.py) in its own window
REM    4) opens the website at http://127.0.0.1:8000 when it is ready
REM  Later runs skip the slow parts. Close the "ChargeCast API" window to stop.
REM  No API key or .env file is needed: all data is in the CSV files.
REM ==========================================================================
setlocal
cd /d "%~dp0"
title ChargeCast setup
if not defined API_PORT set "API_PORT=8000"
set "URL=http://127.0.0.1:%API_PORT%"

REM --- 1. Find Python 3 (the "py" launcher first, then "python") ---
set "PY=py -3"
py -3 --version >nul 2>nul
if not errorlevel 1 goto :havepython
set "PY=python"
python --version >nul 2>nul
if errorlevel 1 goto :nopython
:havepython

REM --- 2. Create the virtual environment once ---
if exist ".venv\Scripts\python.exe" goto :install
echo [1/3] Creating a virtual environment in .venv ...
%PY% -m venv .venv
if errorlevel 1 goto :fail

:install
set "VPY=.venv\Scripts\python.exe"
echo [2/3] Installing packages (first time: a few minutes) ...
"%VPY%" -m pip install -q --disable-pip-version-check -r requirements.txt
if not errorlevel 1 goto :ml
echo.
echo The exact versions in requirements.txt did not install on this Python.
echo Trying the newest versions that fit your Python instead ...
set "LOOSE=%TEMP%\chargecast_requirements.txt"
if exist "%LOOSE%" del "%LOOSE%"
for /f "usebackq tokens=1 delims==" %%a in (`findstr /v /b "#" requirements.txt`) do echo %%a>>"%LOOSE%"
"%VPY%" -m pip install -q --disable-pip-version-check -r "%LOOSE%"
if errorlevel 1 goto :fail

:ml
REM --- 2b. Extra packages for the Phase 3 models (XGBoost, Prophet, PyTorch; about 1 GB) ---
REM     Installed once. If they fail, the website still works: Phase 3 results are saved in CSVs.
if exist ".venv\ml_installed.txt" goto :start
echo [2b/3] Installing the Phase 3 model packages (first time only, can take 5-10 minutes) ...
"%VPY%" -m pip install -q --disable-pip-version-check -r requirements-ml.txt
if not errorlevel 1 goto :mldone
set "LOOSEML=%TEMP%\chargecast_requirements_ml.txt"
if exist "%LOOSEML%" del "%LOOSEML%"
for /f "usebackq tokens=1 delims==" %%a in (`findstr /v /b "# -r" requirements-ml.txt`) do echo %%a>>"%LOOSEML%"
"%VPY%" -m pip install -q --disable-pip-version-check -r "%LOOSEML%"
if not errorlevel 1 goto :mldone
echo WARNING: the Phase 3 model packages did not install. The website still works.
goto :start
:mldone
echo done> ".venv\ml_installed.txt"

:start
REM --- 3. Start the API in its own window (skip if it is already running) ---
curl -s -f "%URL%/api/health" >nul 2>nul && goto :open
echo [3/3] Starting the forecast API (fits the model, about 20 seconds) ...
start "ChargeCast API" "%VPY%" api.py

REM --- 4. Wait until the API answers, then open the browser ---
set /a TRIES=0
:wait
curl -s -f "%URL%/api/health" >nul 2>nul && goto :open
set /a TRIES+=1
if %TRIES% GEQ 90 goto :slow
ping -n 3 127.0.0.1 >nul
goto :wait

:open
echo Ready: %URL%
start "" "%URL%"
exit /b 0

:slow
echo The API has not answered after 3 minutes. Look at the "ChargeCast API" window for an error.
pause
exit /b 1

:nopython
echo Python 3 was not found.
echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH",
echo then double-click this file again.
pause
exit /b 1

:fail
echo.
echo Setup failed. Scroll up for the error message.
pause
exit /b 1
