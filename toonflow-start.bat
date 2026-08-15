@echo off
chcp 936 >nul
cd /d "%~dp0"
call "%~dp0toonflow-app.bat" start
echo.
echo ´ò¿ª:
echo   http://127.0.0.1:11588/
echo   http://127.0.0.1:9088/toonflow-app/
pause
