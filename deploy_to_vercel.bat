@echo off
title Put Azad Ledger Agent on Vercel - keep this window open
cd /d "%~dp0"
where node >nul 2>&1
if errorlevel 1 (
  echo Node.js was not found. Install it from https://nodejs.org and start this file again.
  pause
  exit /b 1
)
node vercel\deploy.mjs
echo.
pause
