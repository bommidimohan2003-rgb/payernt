@echo off
echo ===================================================
echo             Starting Payent Backend API
echo ===================================================
cd /d "%~dp0"

if "%PORT%"=="" set PORT=8001

if exist "..\.venv\Scripts\python.exe" (
    echo [INFO] Activating virtual environment ..\.venv on port %PORT%
    ..\.venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port %PORT% --reload
) else (
    echo [WARNING] Local virtual environment not found. Using global python on port %PORT%...
    python -m uvicorn main:app --host 0.0.0.0 --port %PORT% --reload
)
pause
