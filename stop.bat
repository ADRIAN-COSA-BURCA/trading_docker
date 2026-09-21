@echo off
title Stop Trading Analysis Platform
echo Stopping Trading Analysis Platform...
cd /d "%~dp0"
docker compose down
echo.
echo Done. The app has been stopped.
pause