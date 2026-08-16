@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo EduFlow - Flask Backend
echo ============================================

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating Python virtual environment...
    py -3.12 -m venv .venv
    if errorlevel 1 (
        echo ERROR: Python 3.12 was not found.
        echo Install Python 3.11 or 3.12 and try again.
        pause
        exit /b 1
    )
) else (
    echo [1/3] Virtual environment already exists.
)

echo [2/3] Installing/checking backend dependencies...
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: Could not install Python dependencies.
    pause
    exit /b 1
)

if not exist ".env" (
    copy /Y ".env.example" ".env" >nul
    echo Created .env from .env.example. Update DB_PASSWORD if required.
)

echo [3/3] Starting Flask API on http://127.0.0.1:5000 ...
echo Keep this window open while using the React app.
echo.
.venv\Scripts\python.exe app.py

pause
