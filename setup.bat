@echo off
setlocal
title RightToRent - Project Setup

cd /d "%~dp0"

echo ==========================================
echo       RightToRent Project Setup
echo ==========================================
echo.

echo [1/7] Checking project directory...
echo %CD%

if not exist "backend\requirements.txt" (
    echo ERROR: backend\requirements.txt not found!
    pause
    exit /b 1
)

echo.
echo [2/7] Checking Python...

py -3.11 --version

if errorlevel 1 (
    echo Python 3.11 not found. Trying default Python...
    python --version
    if errorlevel 1 (
        echo ERROR: Python is not installed.
        pause
        exit /b 1
    )
)

echo.
echo [3/7] Creating virtual environment...

if not exist "backend\.venv\Scripts\python.exe" (
    py -3.11 -m venv backend\.venv
    if errorlevel 1 (
        python -m venv backend\.venv
    )
)

if not exist "backend\.venv\Scripts\python.exe" (
    echo ERROR: Virtual environment creation failed.
    pause
    exit /b 1
)

echo.
echo [4/7] Installing Python dependencies...

backend\.venv\Scripts\python.exe -m pip install --upgrade pip

if errorlevel 1 (
    echo ERROR: Pip upgrade failed.
    pause
    exit /b 1
)

backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

if errorlevel 1 (
    echo ERROR: Python dependency installation failed.
    pause
    exit /b 1
)

echo.
echo [5/7] Verifying Python dependencies...

backend\.venv\Scripts\python.exe -m pip check

if errorlevel 1 (
    echo WARNING: Python dependency conflicts detected.
)

echo.
echo [6/7] Installing frontend dependencies...

if not exist "package.json" (
    echo ERROR: package.json not found in project root.
    pause
    exit /b 1
)

call npm install

if errorlevel 1 (
    echo ERROR: Frontend dependency installation failed.
    pause
    exit /b 1
)

echo.
echo [7/7] Verifying installation...

backend\.venv\Scripts\python.exe --version
call npm --version

echo.
echo ==========================================
echo       SETUP COMPLETED SUCCESSFULLY
echo ==========================================
echo.
echo You can now run startup.bat
echo.

pause