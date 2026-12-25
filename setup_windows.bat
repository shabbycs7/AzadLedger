@echo off
setlocal
cd /d "%~dp0"
echo ==================================================
echo  Azad Ledger Agent - first time setup (Windows)
echo ==================================================

rem --- 1. Python 3.11, 3.12 or 3.13 -------------------------------------------
set "PY="
for %%V in (3.12 3.13 3.11) do if not defined PY ( py -%%V --version >nul 2>&1 && set "PY=py -%%V" )
if not defined PY ( python -c "import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>&1 && set "PY=python" )
if not defined PY (
  echo Python 3.11, 3.12 or 3.13 was not found.
  echo Install Python 3.12 from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  goto :fail
)
echo Using: %PY%

rem --- 2. Node.js --------------------------------------------------------------
where npm >nul 2>&1
if errorlevel 1 (
  echo Node.js was not found. Install the LTS version from https://nodejs.org/ and run this file again.
  goto :fail
)

rem --- 3. Python packages ------------------------------------------------------
cd backend
if not exist .venv ( echo Creating the Python environment... & %PY% -m venv .venv || goto :fail )
call .venv\Scripts\activate.bat
echo.
echo [1 of 5] Installing Python packages. This takes a few minutes the first time...
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.lock.txt || goto :fail
python -m app.setup_env || goto :fail

rem --- 4. Database -------------------------------------------------------------
echo.
echo [2 of 5] Preparing the database...
python -m app.create_database || goto :fail
alembic upgrade head || goto :fail
echo.
echo [3 of 5] Loading the law library, the NGO directory and the invented demo cases...
python -m app.seed || goto :fail

rem --- 5. Voice to text and translation (the app works without them) ----------
echo.
echo [4 of 5] Voice to text and translation into English need one download of about 2.4 GB.
echo It stays on this computer and is needed only once.
choice /c YN /n /t 60 /d Y /m "Download it now? Press Y for yes or N for later: "
if errorlevel 2 (
  echo Skipped. You can turn it on later in the Admin dashboard, under Settings and voice.
) else (
  python -m app.get_voice_model
)
cd ..

rem --- 6. Website --------------------------------------------------------------
echo.
echo [5 of 5] Installing the website...
cd frontend
call npm ci --no-fund --no-audit || goto :fail
cd ..

echo.
echo Setup finished. Now double-click start_windows.bat
pause
exit /b 0

:fail
echo.
echo Setup stopped. Read the message above, fix it, and run this file again. It is safe to repeat.
pause
exit /b 1
