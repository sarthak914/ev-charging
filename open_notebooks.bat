@echo off
REM Double-click to open the project notebooks in JupyterLab.
REM Run setup_and_run.bat once first: it creates the .venv with every package the notebooks need.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup_and_run.bat first, it installs everything the notebooks need.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m jupyter lab
