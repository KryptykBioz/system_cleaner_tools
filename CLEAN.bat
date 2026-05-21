@echo off
cd /d "%~dp0"

net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -Command "Start-Process cmd -ArgumentList '/c cd /d \"%~dp0\" ^&^& python clean_game.py ^&^& echo. ^&^& python clean_tmp.py --all --no-confirm ^&^& echo. ^&^& python remove_broken_links.py ^&^& echo. ^&^& pause' -Verb RunAs -Wait"
    exit /b
)

echo Startup game prep...

python clean_game.py
echo.

python clean_tmp.py --all --no-confirm

python remove_broken_links.py

echo.
pause