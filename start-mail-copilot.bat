@echo off
setlocal
set "PROJECT_DIR=%~dp0"

if not exist "%PROJECT_DIR%.venv\Scripts\python.exe" (
  echo ERROR: The app is not installed yet. Run setup.bat first.
  pause
  exit /b 1
)

if not exist "%PROJECT_DIR%frontend\node_modules" (
  echo ERROR: The frontend packages are missing. Run setup.bat first.
  pause
  exit /b 1
)

if not exist "%PROJECT_DIR%frontend\package.json" (
  echo ERROR: Frontend package.json was not found.
  echo Expected: %PROJECT_DIR%frontend\package.json
  pause
  exit /b 1
)

where npm >nul 2>&1
if errorlevel 1 (
  echo ERROR: npm was not found in PATH. Install Node.js, then try again.
  pause
  exit /b 1
)

echo Starting CGU Mail Copilot...

start "CGU Backend" /D "%PROJECT_DIR%" cmd /k "call .venv\Scripts\activate.bat && python -m uvicorn backend.main:app --host 127.0.0.1 --port 8001 --reload"

timeout /t 2 /nobreak >nul

start "CGU Frontend" /D "%PROJECT_DIR%frontend" cmd /k "npm run dev"

echo.
echo Backend:  http://localhost:8001/docs
echo Frontend: http://localhost:5173
echo.
echo Two terminal windows are starting. Close them to stop the app.
