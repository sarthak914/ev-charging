@echo off
REM Double-click this file to start the demo.
REM 1) Starts the API (api.py) in its own window. It also serves the website from the web\ folder.
REM 2) Waits about 20 seconds while it loads the data and fits the model.
REM 3) Opens the website in your default browser.
REM Close the "ChargeCast API" window to stop the demo.
cd /d "%~dp0"
start "ChargeCast API" cmd /k python api.py
timeout /t 20 /nobreak >nul
start "" http://127.0.0.1:8000
