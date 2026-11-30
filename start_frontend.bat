@echo off
echo ================================================================
echo   Multi-Agent AI Insurance Claim Assistant
echo   Frontend Setup Script
echo ================================================================

cd /d "%~dp0frontend"

:: Check Node.js
node --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js not found. Please install Node.js 18+
    pause
    exit /b 1
)

:: Install if needed
if not exist "node_modules" (
    echo [INFO] Installing npm packages...
    npm install
)

echo.
echo [SUCCESS] Starting React frontend on http://localhost:5173
echo.
npm run dev
