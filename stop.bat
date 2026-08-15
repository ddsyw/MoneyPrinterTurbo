@echo off
setlocal EnableExtensions EnableDelayedExpansion
title MoneyPrinterTurbo Stop
cd /d "%~dp0"
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

if not defined PUBLIC_PORT set "PUBLIC_PORT=9088"
if not defined UI_PORT set "UI_PORT=18501"
if not defined TOONFLOW_APP_PORT set "TOONFLOW_APP_PORT=11588"
if not defined PID_DIR set "PID_DIR=%TEMP%\mpt-pids"

if exist "%ROOT%\config.toml" (
  for /f "tokens=1,2 delims== " %%A in ('findstr /B /C:"listen_port" /C:"ui_internal_port" /C:"toonflow_internal_port" "%ROOT%\config.toml" 2^>nul') do (
    if /i "%%A"=="listen_port" set "PUBLIC_PORT=%%B"
    if /i "%%A"=="ui_internal_port" set "UI_PORT=%%B"
    if /i "%%A"=="toonflow_internal_port" set "TOONFLOW_APP_PORT=%%B"
  )
)

echo === MoneyPrinterTurbo stop ===

if exist "%ROOT%\scripts\toonflow-app.bat" call "%ROOT%\scripts\toonflow-app.bat" stop
if exist "%ROOT%\toonflow-app.bat" if not exist "%ROOT%\scripts\toonflow-app.bat" call "%ROOT%\toonflow-app.bat" stop

call :stop_pidfile "%PID_DIR%\api.pid"
call :stop_pidfile "%PID_DIR%\webui.pid"
call :stop_pidfile "%PID_DIR%\toonflow-app.pid"

call :free_port %PUBLIC_PORT%
call :free_port %UI_PORT%
call :free_port %TOONFLOW_APP_PORT%

echo done.
pause
exit /b 0

:stop_pidfile
set "F=%~1"
if not exist "%F%" exit /b 0
set /p PID=<"%F%"
if defined PID if not "%PID%"=="pending" (
  echo stop PID %PID%
  taskkill /PID %PID% /T /F >nul 2>&1
)
del /f /q "%F%" >nul 2>&1
exit /b 0

:free_port
set "PORT_TO_FREE=%~1"
if "%PORT_TO_FREE%"=="" exit /b 0
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /C:":%PORT_TO_FREE% " ^| findstr /I "LISTENING"') do (
  if not "%%P"=="0" if not "%%P"=="" (
    echo   free %PORT_TO_FREE% PID %%P
    taskkill /PID %%P /T /F >nul 2>&1
  )
)
exit /b 0