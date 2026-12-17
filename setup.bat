@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title HealthNav - one-time setup
echo.
echo ==============================================
echo   HealthNav - one-time setup
echo ==============================================
echo.

rem ---------- 1. find Python ----------
set "PY="
python --version >nul 2>&1
if not errorlevel 1 set "PY=python"
if not defined PY (
    py -3 --version >nul 2>&1
    if not errorlevel 1 set "PY=py -3"
)
if not defined PY goto :nopython

rem ---------- 2. virtual environment ----------
if exist "venv\Scripts\python.exe" goto :venv_ok
echo [1/6] Creating virtual environment...
%PY% -m venv venv
if errorlevel 1 goto :venvfail
:venv_ok
call "venv\Scripts\activate.bat"

echo [2/6] Installing required packages (needs internet, takes 1-2 minutes)...
python -m pip install --upgrade pip >nul 2>&1
pip install -r requirements.txt
if errorlevel 1 goto :pipfail

rem ---------- 3. settings file ----------
if exist ".env" goto :env_ok
echo [3/6] Creating your settings file (.env)...
python scripts\init_env.py
echo.
echo  Notepad will open now. Change DB_PASSWORD to your MySQL password,
echo  save the file (Ctrl+S) and close Notepad to continue.
echo.
pause
start /wait notepad ".env"
:env_ok

rem ---------- 4. database connection ----------
echo [4/6] Checking the MySQL connection...
python scripts\check_db.py
if errorlevel 1 goto :dbfail

rem ---------- 5. tables ----------
echo [5/6] Creating database tables...
python manage.py migrate
if errorlevel 1 goto :migratefail

rem ---------- 6. demo data ----------
echo.
set "LOADDEMO=Y"
set /p LOADDEMO="[6/6] Load fictional demo data and demo accounts? (Y/N, default Y): "
if /i "%LOADDEMO%"=="N" goto :done
python manage.py seed_demo
if errorlevel 1 goto :seedfail

:done
echo.
echo ==============================================
echo   Setup complete!
echo   From now on just double-click run.bat
echo ==============================================
pause
exit /b 0

:nopython
echo [ERROR] Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/
echo         and tick "Add python.exe to PATH" during installation. Then run setup.bat again.
pause
exit /b 1

:venvfail
echo [ERROR] Could not create the virtual environment. See Troubleshooting in README.md.
pause
exit /b 1

:pipfail
echo [ERROR] Package installation failed. Check your internet connection and try again.
pause
exit /b 1

:dbfail
echo.
echo [ERROR] Fix the problem described above, then run setup.bat again.
pause
exit /b 1

:migratefail
echo [ERROR] Creating tables failed. See Troubleshooting in README.md.
pause
exit /b 1

:seedfail
echo [ERROR] Loading demo data failed. See Troubleshooting in README.md.
pause
exit /b 1
