@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
    echo Run start.cmd first to install the app. See README for the local model.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -c "import langgraph.graph" 2>nul || ".venv\Scripts\python.exe" -m pip install -r requirements.txt || exit /b 1
".venv\Scripts\python.exe" -m tracebench.runtime --open %*
if errorlevel 1 pause
