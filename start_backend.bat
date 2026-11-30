@echo off
echo ================================================================
echo   InsurAI — Multi-Agent AI Insurance Claim Assistant
echo   Backend Startup Script (v2.0)
echo ================================================================

cd /d "%~dp0backend"

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Please install Python 3.10+
    pause
    exit /b 1
)

:: Prefer .venv (or fallback to venv if already created)
if exist ".venv\Scripts\python.exe" (
    set "PY_EXE=.venv\Scripts\python.exe"
) else if exist "venv\Scripts\python.exe" (
    set "PY_EXE=venv\Scripts\python.exe"
) else (
    echo [INFO] Creating virtual environment in backend\.venv...
    python -m venv .venv
    set "PY_EXE=.venv\Scripts\python.exe"
)

echo [INFO] Verifying dependencies...
"%PY_EXE%" -m pip install -r requirements.txt --quiet

if not exist ".env" (
    echo [INFO] Creating .env from .env.example...
    copy .env.example .env >nul
)

if not exist "ml\claim_classifier.joblib" (
    echo [INFO] Training local Scikit-learn ML models...
    "%PY_EXE%" ml\train_model.py
)

echo.
echo [SUCCESS] Backend ready! Starting Flask on http://127.0.0.1:5000
echo.
"%PY_EXE%" app.py
