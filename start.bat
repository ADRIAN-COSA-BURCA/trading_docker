@echo off
title Trading Analysis Platform
echo ============================================
echo   Starting Trading Analysis Platform...
echo ============================================
echo.

cd /d "%~dp0"

docker compose up --build -d

if %errorlevel% neq 0 (
    echo.
    echo ❌ Something went wrong. Make sure Docker Desktop is running.
    pause
    exit /b 1
)

echo.
echo Waiting for the app to start...
timeout /t 8 /nobreak >nul

echo Opening browser...
start http://localhost:8080

echo.
echo ============================================
echo   App is running in the background.
echo   To stop it later, double-click stop.bat
echo ============================================
pause