@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>&1
  if errorlevel 1 (
    python -m venv .venv
  ) else (
    py -3 -m venv .venv
  )
  if errorlevel 1 goto fail
)
set "P=.venv\Scripts\python.exe"
if /i "%~1"=="bge" (
  "%P%" -m pip install -r requirements-bge.txt || goto fail
  "%P%" -m tracebench.embeddings || goto fail
) else (
  "%P%" -c "import fastapi, uvicorn, python_multipart, pypdf, langgraph.graph" 2>nul || "%P%" -m pip install -r requirements.txt || goto fail
)
"%P%" -m tracebench --open
if errorlevel 1 goto fail
exit /b 0
:fail
echo Start failed. Check Python 3.11-3.13 and your network connection.
pause
exit /b 1
