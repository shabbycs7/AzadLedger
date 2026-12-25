@echo off
title Azad Ledger Agent online - keep this window open
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
  echo Run setup_windows.bat first.
  pause
  exit /b 1
)
cd backend
echo Checking the database...
.venv\Scripts\python.exe -c "import tesserocr" >nul 2>&1
if errorlevel 1 .venv\Scripts\python.exe -m pip install --quiet -r requirements.lock.txt
.venv\Scripts\python.exe -m alembic upgrade head >nul 2>&1 && .venv\Scripts\python.exe -m app.seed <nul >nul 2>&1
if errorlevel 1 (
  echo The database could not be prepared. Run setup_windows.bat once, then start this file again.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m app.share_online
echo.
pause
