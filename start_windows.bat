@echo off
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
  echo Run setup_windows.bat first.
  pause
  exit /b 1
)
pushd backend
.venv\Scripts\python.exe -c "import tesserocr" >nul 2>&1
if errorlevel 1 (
  echo Installing what this new version needs. This happens once...
  .venv\Scripts\python.exe -m pip install --quiet -r requirements.lock.txt
)
echo Checking the database...
.venv\Scripts\python.exe -m alembic upgrade head >nul 2>&1 && .venv\Scripts\python.exe -m app.seed <nul >nul 2>&1
if errorlevel 1 (
  popd
  echo The database could not be prepared. Run setup_windows.bat once, then start again.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m app.get_voice_model missing >nul 2>&1
if not errorlevel 1 goto :models_ready
if exist "models\ask_no_more.txt" goto :models_ready
echo.
echo Better Urdu voice to text and translation into English need one download.
echo It is up to 2.4 GB, stays on this computer and is needed only once.
choice /c YN /n /m "Download it now? Press Y for yes or N for later: "
if errorlevel 2 (
  echo later> "models\ask_no_more.txt"
  echo You can do it any time in the Admin dashboard, under Settings and voice.
) else (
  .venv\Scripts\python.exe -m app.get_voice_model
)
:models_ready
popd
echo Starting Azad Ledger Agent in two windows. Close those windows to stop it.
start "Azad Ledger Agent backend" cmd /k "cd /d "%~dp0backend" && .venv\Scripts\python.exe -m uvicorn app.main:app --port 8000"
start "Azad Ledger Agent website" cmd /k "cd /d "%~dp0frontend" && npm run dev"
echo Getting ready. Your browser opens by itself...
set /a TRIES=0
:wait
timeout /t 2 /nobreak >nul
set /a TRIES+=1
curl -s -f -o nul http://127.0.0.1:8000/api/health && goto :ready
if %TRIES% lss 45 goto :wait
echo The backend is slow to start. Look at its window for a message.
:ready
start "" http://localhost:5173
