@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0\.."
set "ROOT=%CD%"

if not defined TOONFLOW_APP_DIR set "TOONFLOW_APP_DIR=%ROOT%\vendor\toonflow-app"
if not defined TOONFLOW_APP_PORT set "TOONFLOW_APP_PORT=11588"
if not defined TOONFLOW_APP_LOG set "TOONFLOW_APP_LOG=%TEMP%\mpt-toonflow-app.log"
if not defined PID_DIR set "PID_DIR=%TEMP%\mpt-pids"
if not defined NODE_ENV set "NODE_ENV=production"
set "PID_FILE=%PID_DIR%\toonflow-app.pid"
set "PORT=%TOONFLOW_APP_PORT%"
set "APP_DIR=%TOONFLOW_APP_DIR%"
set "LOG=%TOONFLOW_APP_LOG%"

if not exist "%PID_DIR%" mkdir "%PID_DIR%" >nul 2>&1

set "CMD=%~1"
if "%CMD%"=="" goto :usage
if /i "%CMD%"=="start" goto :start
if /i "%CMD%"=="stop" goto :stop
if /i "%CMD%"=="restart" goto :restart
if /i "%CMD%"=="status" goto :status
if /i "%CMD%"=="install" goto :install
goto :usage

:usage
echo Usage: %~nx0 {start^|stop^|restart^|status^|install}
echo   PORT=%PORT% DIR=%APP_DIR%
exit /b 1

:need_dir
if not exist "%APP_DIR%" (
  echo ERROR: missing %APP_DIR%
  exit /b 1
)
if exist "%APP_DIR%\src\app.ts" exit /b 0
echo ERROR: incomplete Toonflow dir (need src\app.ts; bundle start disabled)
exit /b 1

:ensure_node
where node >nul 2>&1
if errorlevel 1 (
  echo ERROR: need Node.js
  exit /b 1
)
exit /b 0

:free_port
set "FP=%~1"
if "%FP%"=="" exit /b 0
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /C:":%FP% " ^| findstr /I "LISTENING"') do (
  if not "%%P"=="0" if not "%%P"=="" (
    echo   free %FP% PID %%P
    taskkill /PID %%P /T /F >nul 2>&1
  )
)
exit /b 0

:sleep1
ping 127.0.0.1 -n 2 >nul
exit /b 0

:install_deps
call :need_dir
if errorlevel 1 exit /b 1
call :ensure_node
if errorlevel 1 exit /b 1
pushd "%APP_DIR%"
if exist "node_modules\express" if exist "node_modules\tsx" if /i not "%FORCE_INSTALL%"=="1" (
  echo deps ok
  popd
  exit /b 0
)
echo installing deps...
copy /y package.json package.json.mpt-backup >nul
if exist "%ROOT%\scripts\strip-toonflow-deps.js" node "%ROOT%\scripts\strip-toonflow-deps.js"
set "RC=0"
where yarn >nul 2>&1
if not errorlevel 1 (
  call yarn install --ignore-engines
  set "RC=!errorlevel!"
) else (
  call npm install --legacy-peer-deps
  set "RC=!errorlevel!"
)
move /y package.json.mpt-backup package.json >nul
popd
if not "!RC!"=="0" (
  echo ERROR: install failed !RC!
  exit /b 1
)
echo deps done
exit /b 0

:install
if /i "%~2"=="--force" set "FORCE_INSTALL=1"
call :install_deps
exit /b %errorlevel%

:start
call :need_dir
if errorlevel 1 exit /b 1
call :ensure_node
if errorlevel 1 exit /b 1
call :install_deps
if errorlevel 1 exit /b 1
if not exist "%APP_DIR%\src\types" mkdir "%APP_DIR%\src\types" >nul 2>&1

for /f "tokens=5" %%P in ('netstat -ano ^| findstr /C:":%PORT% " ^| findstr /I "LISTENING"') do (
  if not "%%P"=="0" if not "%%P"=="" (
    > "%PID_FILE%" echo %%P
    echo Toonflow already running PID=%%P port=%PORT%
    exit /b 0
  )
)

if exist "%PID_FILE%" (
  set /p OLD_PID=<"%PID_FILE%"
  if defined OLD_PID if not "!OLD_PID!"=="pending" taskkill /PID !OLD_PID! /T /F >nul 2>&1
  del /f /q "%PID_FILE%" >nul 2>&1
)
call :free_port %PORT%

set "TSX_CMD=%APP_DIR%\node_modules\.bin\tsx.cmd"
if not exist "%APP_DIR%\src\app.ts" (
  echo ERROR: missing %APP_DIR%\src\app.ts - only source start is allowed
  exit /b 1
)
if not exist "%TSX_CMD%" (
  echo ERROR: missing tsx. Run: scripts\toonflow-app.bat install
  exit /b 1
)
if exist "%ROOT%\scripts\verify-toonflow-fixes.js" (
  node "%ROOT%\scripts\verify-toonflow-fixes.js"
  if errorlevel 1 (
    echo ERROR: Toonflow fix verification failed - refuse to start
    exit /b 1
  )
)
rem disable broken packaged bundle so it cannot be started by mistake
if exist "%APP_DIR%\data\serve\app.js" (
  if not exist "%APP_DIR%\data\serve\app.js.disabled" (
    move /y "%APP_DIR%\data\serve\app.js" "%APP_DIR%\data\serve\app.js.disabled" >nul 2>&1
  ) else (
    del /f /q "%APP_DIR%\data\serve\app.js" >nul 2>&1
  )
)
echo start Toonflow source port=%PORT%
powershell -NoProfile -ExecutionPolicy Bypass -Command "$env:PORT='%PORT%'; $env:TOONFLOW_PORT='%PORT%'; $env:NODE_ENV='dev'; $p=Start-Process -FilePath '%TSX_CMD%' -ArgumentList @('src\app.ts') -WorkingDirectory '%APP_DIR%' -WindowStyle Hidden -RedirectStandardOutput '%LOG%' -RedirectStandardError '%LOG%.err' -PassThru; if($p){ Set-Content -LiteralPath '%PID_FILE%' -Value $p.Id -Encoding ASCII; Write-Host ('pid='+$p.Id) }"

if /i "%MPT_TOONFLOW_NOWAIT%"=="1" (
  echo Toonflow launched background
  echo URL: http://127.0.0.1:%PORT%/
  exit /b 0
)

echo|set /p=wait Toonflow
for /l %%i in (1,1,60) do (
  curl.exe -s -o NUL -m 2 http://127.0.0.1:%PORT%/atelier-skin.css >nul 2>&1
  if not errorlevel 1 (
    for /f "tokens=5" %%P in ('netstat -ano ^| findstr /C:":%PORT% " ^| findstr /I "LISTENING"') do (
      if not "%%P"=="0" if not "%%P"=="" > "%PID_FILE%" echo %%P
    )
    echo  ok
    echo URL: http://127.0.0.1:%PORT%/
    exit /b 0
  )
  echo|set /p=.
  call :sleep1
)
echo  timeout, see %LOG%
exit /b 1

:stop
if exist "%PID_FILE%" (
  set /p PID=<"%PID_FILE%"
  if defined PID if not "!PID!"=="pending" (
    echo stop Toonflow PID=!PID!
    taskkill /PID !PID! /T /F >nul 2>&1
  )
  del /f /q "%PID_FILE%" >nul 2>&1
)
call :free_port %PORT%
echo Toonflow stopped
exit /b 0

:restart
call :stop
call :start
exit /b %errorlevel%

:status
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /C:":%PORT% " ^| findstr /I "LISTENING"') do (
  if not "%%P"=="0" if not "%%P"=="" (
    echo running pid=%%P port=%PORT%
    exit /b 0
  )
)
echo stopped
exit /b 0