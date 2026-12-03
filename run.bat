@echo off
REM SalesRevive one-command start for Windows.
REM Needs Python 3.11 or 3.12 (python.org). Node.js 18+ only to build the web UI (Phase 6+).
setlocal
cd /d "%~dp0"

REM ---- pick a Python 3.11/3.12 interpreter ----
set "PY="
py -3.12 -c "import sys" >nul 2>&1 && set "PY=py -3.12"
if not defined PY py -3.11 -c "import sys" >nul 2>&1 && set "PY=py -3.11"
if not defined PY (
  python -c "import sys; sys.exit(0 if sys.version_info[:2] in ((3,11),(3,12)) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo [SalesRevive] Python 3.11 or 3.12 is required. Install it from https://www.python.org/downloads/
  goto :err
)

REM ---- virtual environment + packages (re-installs only when requirements.txt changes) ----
if not exist backend\.venv (
  echo [SalesRevive] Creating virtual environment with %PY% ...
  %PY% -m venv backend\.venv || goto :err
)
call backend\.venv\Scripts\activate.bat
fc /b backend\requirements.txt backend\.venv\requirements.installed >nul 2>&1
if errorlevel 1 (
  echo [SalesRevive] Installing Python packages - first run takes a few minutes...
  python -m pip install --upgrade pip >nul
  python -m pip install -r backend\requirements.txt || goto :err
  copy /y backend\requirements.txt backend\.venv\requirements.installed >nul
)

REM ---- settings ----
if not exist .env (
  copy .env.example .env >nul
  echo [SalesRevive] Created .env from .env.example - demo mode, no keys needed.
)

REM ---- database ----
echo [SalesRevive] Preparing the synthetic database...
pushd backend
python -m app.db.seed || (popd & goto :err)
popd

REM ---- web UI (built once, if the frontend exists and Node.js is installed) ----
if exist frontend\package.json if not exist frontend\dist\index.html (
  where npm >nul 2>&1
  if errorlevel 1 (
    echo [SalesRevive] Node.js not found - skipping the web UI build. The API still works.
  ) else (
    echo [SalesRevive] Building the web UI...
    pushd frontend
    call npm install || (popd & goto :err)
    call npm run build || (popd & goto :err)
    popd
  )
)

echo.
echo [SalesRevive] Starting on http://localhost:8000  (Ctrl+C to stop)
start "" http://localhost:8000
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
goto :eof

:err
echo [SalesRevive] Setup failed - see the message above.
pause
exit /b 1
