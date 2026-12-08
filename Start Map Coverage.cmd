@echo off
rem Double-click to start Map Coverage. Gets the latest vault from GitHub first, then opens the app in the browser.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo The .venv folder is missing. Set it up once as the README says, then try again.
  pause
  exit /b 1
)
echo Getting the latest vault from GitHub...
git pull --ff-only
if errorlevel 1 echo Could not pull. Carrying on with what is on this laptop.
".venv\Scripts\python.exe" -m app.launch
rem Stays open only if something went wrong, so the message can be read. Close in the app ends it cleanly.
if errorlevel 1 pause
