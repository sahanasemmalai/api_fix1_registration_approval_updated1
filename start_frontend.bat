@echo off
setlocal
cd /d "%~dp0"
echo ============================================
echo EduFlow - React Frontend
echo ============================================
if not exist "node_modules" (
    echo Installing frontend dependencies...
    npm install
    if errorlevel 1 (
        echo ERROR: npm install failed.
        pause
        exit /b 1
    )
)
echo Starting Vite on http://localhost:5173 ...
echo Keep this window open while using EduFlow.
echo.
npm run dev
pause
