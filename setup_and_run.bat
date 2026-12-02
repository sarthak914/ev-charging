@echo off
REM ==========================================================================
REM  EV charging demand project: one-click setup (Windows)
REM  Double-click this file. The first run takes about 10 minutes:
REM    1) creates a private Python environment in the .venv folder
REM    2) installs every package from requirements.txt (PyTorch is the big one)
REM    3) opens JupyterLab in your browser with the Phase 1 / 2 / 3 notebooks
REM  Later runs skip the slow parts and open JupyterLab in a few seconds.
REM  To stop, close this window.
REM  No API key or .env file is needed: all data is in the CSV files.
REM ==========================================================================
setlocal
cd /d "%~dp0"
title EV charging demand - JupyterLab

REM --- 1. Find Python 3 (the "py" launcher first, then "python") ---
set "PY=py -3"
py -3 --version >nul 2>nul
if not errorlevel 1 goto :havepython
set "PY=python"
python --version >nul 2>nul
if errorlevel 1 goto :nopython
:havepython

REM --- 2. Create the virtual environment once ---
set "VPY=.venv\Scripts\python.exe"
if exist "%VPY%" goto :install
echo [1/3] Creating a virtual environment in .venv ...
%PY% -m venv .venv
if errorlevel 1 goto :fail

:install
REM --- 3. Install the packages once (a marker file remembers that it worked) ---
if exist ".venv\installed.txt" goto :run
echo [2/3] Installing packages (first time only, about 10 minutes) ...
"%VPY%" -m pip install -q --disable-pip-version-check -r requirements.txt
if not errorlevel 1 goto :installed
echo.
echo The exact versions in requirements.txt did not install on this Python.
echo Trying the newest versions that fit your Python instead ...
set "LOOSE=%TEMP%\ev_charging_requirements.txt"
if exist "%LOOSE%" del "%LOOSE%"
for /f "usebackq tokens=1 delims==" %%a in (`findstr /v /b "#" requirements.txt`) do echo %%a>>"%LOOSE%"
"%VPY%" -m pip install -q --disable-pip-version-check -r "%LOOSE%"
if errorlevel 1 goto :fail
:installed
echo done> ".venv\installed.txt"

:run
REM --- 4. Open JupyterLab (it opens your browser by itself) ---
echo [3/3] Opening JupyterLab. Run the notebooks in order: Phase 1, Phase 2, Phase 3.
"%VPY%" -m jupyter lab
exit /b 0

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
