@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if not exist "%~dp0scripts\toonflow-app.bat" (
  echo ERROR: missing scripts\toonflow-app.bat
  pause
  exit /b 1
)
call "%~dp0scripts\toonflow-app.bat" %*
exit /b %errorlevel%