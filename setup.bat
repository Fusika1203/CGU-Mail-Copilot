@echo off
rem One-click setup for CGU Mail Copilot on Windows.
rem   Double-click it, or run "setup.bat /quiet" to skip every question (for scripts).
rem It checks Python and Node.js (and offers to install them with winget), creates .venv,
rem installs the Python and frontend packages, then offers to start the app.
rem Safe to run again: it only adds what is missing. It never creates .env or touches data\.
setlocal EnableExtensions
cd /d "%~dp0"
title CGU Mail Copilot setup

set "QUIET="
if /i "%~1"=="/quiet" set "QUIET=1"

echo.
echo  CGU Mail Copilot setup
echo  ======================
echo.

rem -- 1. Python 3.11 to 3.14 ---------------------------------------------------
rem The py launcher is tried first: "python" may be the Microsoft Store placeholder.
echo [1/4] Looking for Python 3.11 or newer...
set "PY="
for %%P in ("py -3.13" "py -3.12" "py -3.14" "py -3.11" "python") do (
  if not defined PY (
    %%~P -c "import sys; sys.exit(0 if (3, 11) <= sys.version_info[:2] < (3, 15) else 1)" >nul 2>&1 && set "PY=%%~P"
  )
)
if defined PY goto :python_ok
echo       Python 3.11 or newer was not found.
call :offer_install "Python 3.13" Python.Python.3.13 "https://www.python.org/downloads/ - tick Add python.exe to PATH"
goto :fail
:python_ok
for /f "delims=" %%V in ('%PY% -c "import platform; print(platform.python_version())"') do set "PYVER=%%V"
echo       Found Python %PYVER% ^(%PY%^).

rem -- 2. Node.js 20.19+ or 22.12+ (what Vite 8 needs) -----------------------------
echo [2/4] Looking for Node.js 20.19 or newer...
node -e "const [a,b]=process.versions.node.split('.').map(Number); process.exit((a===20&&b>=19)||(a===22&&b>=12)||a===21||a>22?0:1)" >nul 2>&1
if not errorlevel 1 goto :node_ok
echo       Node.js 20.19 or newer was not found.
call :offer_install "Node.js LTS" OpenJS.NodeJS.LTS "https://nodejs.org/ - the LTS version"
goto :fail
:node_ok
for /f "delims=" %%V in ('node --version') do set "NODEVER=%%V"
echo       Found Node.js %NODEVER%.

rem -- 3. Python packages in .venv ----------------------------------------------
echo [3/4] Installing the Python packages into .venv. The first time takes 1 to 3 minutes...
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys" >nul 2>&1 || (
    echo       The existing .venv does not work here. Creating it again.
    rmdir /s /q ".venv"
  )
)
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv || goto :fail_venv
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --upgrade pip >nul 2>&1
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --quiet -r requirements.txt || goto :fail_pip
echo       Python packages are ready.

rem -- 4. Frontend packages -----------------------------------------------------
echo [4/4] Installing the frontend packages. The first time takes a few minutes...
pushd frontend
call npm install --no-audit --no-fund || (popd & goto :fail_npm)
popd
echo       Frontend packages are ready.

echo.
echo  Setup finished.
echo.
echo  Next steps:
echo    1. Start the app: double-click start-mail-copilot.bat
echo    2. In the app, open Settings ^> Connection and paste your CGU AIR key.
echo       Get it at https://air.cgu.edu.tw/mercuryapi/me with your CGU Microsoft 365 account.
echo    3. To fetch mail, open classic Outlook on Windows and sign in.
echo.
if defined QUIET exit /b 0
choice /c YN /n /m "Start CGU Mail Copilot now? [Y/N] "
if errorlevel 2 goto :done
call "%~dp0start-mail-copilot.bat"
goto :done

rem -- Helpers ------------------------------------------------------------------

:offer_install
rem %1 name to show, %2 winget package id, %3 manual download hint
where winget >nul 2>&1
if errorlevel 1 goto :manual_install
if defined QUIET goto :manual_install
choice /c YN /n /m "      Install %~1 now with winget? [Y/N] "
if errorlevel 2 goto :manual_install
winget install -e --id %~2 --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto :manual_install
echo.
set "INSTALLED=%~1"
exit /b 0
:manual_install
echo       Install it from %~3,
echo       then run setup.bat again.
exit /b 0

:fail_venv
echo       Could not create .venv with %PY%.
goto :fail
:fail_pip
echo       pip could not install the packages. Check your internet connection and run setup.bat again.
goto :fail
:fail_npm
echo       npm could not install the frontend packages. Check your internet connection and run setup.bat again.
goto :fail

:fail
echo.
if defined INSTALLED goto :restart
echo  Setup did not finish. Fix the problem above, then run setup.bat again.
if not defined QUIET pause
exit /b 1

:restart
echo  %INSTALLED% is installed. Close this window and run setup.bat again,
echo  so Windows can find the new program.
if not defined QUIET pause
exit /b 1

:done
if not defined QUIET pause
exit /b 0
