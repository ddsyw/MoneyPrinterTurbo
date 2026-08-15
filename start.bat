@echo off
setlocal EnableExtensions EnableDelayedExpansion
title MoneyPrinterTurbo
cd /d "%~dp0"
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "PYTHONPATH=%ROOT%"

if defined PORT set "PUBLIC_PORT=%PORT%"
if not defined PUBLIC_PORT if defined API_PORT set "PUBLIC_PORT=%API_PORT%"
if not defined PUBLIC_PORT set "PUBLIC_PORT=9088"
if not defined UI_PORT set "UI_PORT=18501"
if not defined TOONFLOW_APP_PORT set "TOONFLOW_APP_PORT=11588"

if exist "%ROOT%\config.toml" (
  for /f "tokens=1,2 delims== " %%A in ('findstr /B /C:"listen_port" /C:"ui_internal_port" /C:"toonflow_internal_port" "%ROOT%\config.toml" 2^>nul') do (
    if /i "%%A"=="listen_port" if not defined PORT if not defined API_PORT set "PUBLIC_PORT=%%B"
    if /i "%%A"=="ui_internal_port" if not defined UI_PORT set "UI_PORT=%%B"
    if /i "%%A"=="toonflow_internal_port" if not defined TOONFLOW_APP_PORT set "TOONFLOW_APP_PORT=%%B"
  )
)

if not defined PUBLIC_PORT set "PUBLIC_PORT=9088"
if not defined UI_PORT set "UI_PORT=18501"
if not defined TOONFLOW_APP_PORT set "TOONFLOW_APP_PORT=11588"
set "API_PORT=%PUBLIC_PORT%"

if not defined PID_DIR set "PID_DIR=%TEMP%\mpt-pids"
if not defined API_LOG set "API_LOG=%TEMP%\mpt-api.log"
if not defined UI_LOG set "UI_LOG=%TEMP%\mpt-webui.log"
if not defined TOONFLOW_APP_LOG set "TOONFLOW_APP_LOG=%TEMP%\mpt-toonflow-app.log"
if not exist "%PID_DIR%" mkdir "%PID_DIR%" >nul 2>&1

set "TOONFLOW_BAT="
if exist "%ROOT%\scripts\toonflow-app.bat" set "TOONFLOW_BAT=%ROOT%\scripts\toonflow-app.bat"
if not defined TOONFLOW_BAT if exist "%ROOT%\toonflow-app.bat" set "TOONFLOW_BAT=%ROOT%\toonflow-app.bat"

echo ========================================
echo  MoneyPrinterTurbo  port %PUBLIC_PORT%
echo ========================================
echo ROOT=%ROOT%
echo.

echo [1/4] free ports...
call :free_port %PUBLIC_PORT%
call :free_port %UI_PORT%
call :free_port %TOONFLOW_APP_PORT%

set "PYTHON_EXE="
where python >nul 2>&1
if not errorlevel 1 set "PYTHON_EXE=python"
if not defined PYTHON_EXE (
  where py >nul 2>&1
  if not errorlevel 1 set "PYTHON_EXE=py"
)
if not defined PYTHON_EXE (
  echo ERROR: Python not found.
  goto :end_fail
)

echo [2/4] start API/gateway on %PUBLIC_PORT%
> "%TEMP%\mpt-run-api.py" (
  echo import os
  echo import uvicorn
  echo from app.config import config
  echo port = int^(os.environ.get^("PUBLIC_PORT", "%PUBLIC_PORT%"^)^)
  echo uvicorn.run^("app.asgi:app", host=config.listen_host, port=port, log_level="info"^)
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "$env:PYTHONPATH='%ROOT%'; $env:PUBLIC_PORT='%PUBLIC_PORT%'; $p=Start-Process -FilePath '%PYTHON_EXE%' -ArgumentList @('%TEMP%\mpt-run-api.py') -WorkingDirectory '%ROOT%' -WindowStyle Hidden -RedirectStandardOutput '%API_LOG%' -RedirectStandardError '%API_LOG%.err' -PassThru; if($p){ Set-Content -LiteralPath '%PID_DIR%\api.pid' -Value $p.Id -Encoding ASCII; exit 0 } else { exit 1 }"
if errorlevel 1 (
  echo ERROR: failed to start API
  goto :end_fail
)

where streamlit.cmd >nul 2>&1
if errorlevel 1 where streamlit >nul 2>&1
if errorlevel 1 (
  echo [3/4] streamlit not found, skip WebUI
) else (
  echo [3/4] start Streamlit on %UI_PORT%
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$env:PYTHONPATH='%ROOT%'; $cmd=Get-Command streamlit.cmd -ErrorAction SilentlyContinue; if(-not $cmd){$cmd=Get-Command streamlit -ErrorAction SilentlyContinue}; if(-not $cmd){ exit 0 }; $p=Start-Process -FilePath $cmd.Source -ArgumentList @('run','webui\Main.py','--server.port','%UI_PORT%','--server.address','127.0.0.1','--server.baseUrlPath','webui','--server.headless','true','--server.enableCORS','false','--server.enableXsrfProtection','false','--browser.gatherUsageStats','false') -WorkingDirectory '%ROOT%' -WindowStyle Hidden -RedirectStandardOutput '%UI_LOG%' -RedirectStandardError '%UI_LOG%.err' -PassThru; if($p){ Set-Content -LiteralPath '%PID_DIR%\webui.pid' -Value $p.Id -Encoding ASCII }"
)

if defined TOONFLOW_BAT (
  echo [4/4] start Toonflow on %TOONFLOW_APP_PORT%
  set "MPT_TOONFLOW_NOWAIT=1"
  set "TOONFLOW_APP_PORT=%TOONFLOW_APP_PORT%"
  set "TOONFLOW_APP_LOG=%TOONFLOW_APP_LOG%"
  set "PID_DIR=%PID_DIR%"
  call "%TOONFLOW_BAT%" start
) else (
  echo ERROR: missing scripts\toonflow-app.bat
)

echo.
echo waiting API
for /l %%i in (1,1,45) do (
  call :http_ok http://127.0.0.1:%PUBLIC_PORT%/docs
  if not errorlevel 1 (
    echo  API ok
    goto :after_api
  )
  echo|set /p=.
  call :sleep1
)
echo  API timeout, see %API_LOG%

:after_api
if defined TOONFLOW_BAT (
  echo waiting Toonflow
  for /l %%i in (1,1,45) do (
    call :http_ok http://127.0.0.1:%TOONFLOW_APP_PORT%/atelier-skin.css
    if not errorlevel 1 (
      echo  Toonflow ok
      goto :ready_done
    )
    echo|set /p=.
    call :sleep1
  )
  echo  Toonflow timeout, see %TOONFLOW_APP_LOG%
)

:ready_done
echo.
echo ========================================
echo  READY  http://127.0.0.1:%PUBLIC_PORT%/
echo ========================================
echo  Home       http://127.0.0.1:%PUBLIC_PORT%/
echo  Streamlit  http://127.0.0.1:%PUBLIC_PORT%/webui/
echo  Toonflow   http://127.0.0.1:%PUBLIC_PORT%/toonflow/
echo  Direct     http://127.0.0.1:%PUBLIC_PORT%/toonflow-app/
echo  Studio     http://127.0.0.1:%PUBLIC_PORT%/studio/
echo  Docs       http://127.0.0.1:%PUBLIC_PORT%/docs
echo.
echo  logs: %API_LOG%
echo        %UI_LOG%
echo        %TOONFLOW_APP_LOG%
echo  stop: stop.bat
echo ========================================
echo.
echo Close this window anytime. Services stay running.
if /i not "%MPT_NO_PAUSE%"=="1" pause
exit /b 0

:http_ok
curl.exe -s -o NUL -m 2 "%~1" >nul 2>&1
if not errorlevel 1 exit /b 0
exit /b 1

:sleep1
ping 127.0.0.1 -n 2 >nul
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

:end_fail
echo.
echo START FAILED.
if /i not "%MPT_NO_PAUSE%"=="1" pause
exit /b 1