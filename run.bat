@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title HealthNav server

if not exist "venv\Scripts\activate.bat" goto :nosetup
call "venv\Scripts\activate.bat"

python manage.py migrate --noinput
if errorlevel 1 goto :fail

echo.
echo ==============================================
echo   HealthNav is starting...
echo   Open:  http://127.0.0.1:8000/
echo   Stop the server with Ctrl+C or by closing this window.
echo ==============================================
echo.
start "" /min cmd /c "ping -n 5 127.0.0.1 >nul & start http://127.0.0.1:8000/"
python manage.py runserver 127.0.0.1:8000
pause
exit /b 0

:nosetup
echo [ERROR] HealthNav is not set up yet. Double-click setup.bat first.
pause
exit /b 1

:fail
echo [ERROR] The database is not reachable. Is MySQL running and is .env correct? See README.md.
pause
exit /b 1
