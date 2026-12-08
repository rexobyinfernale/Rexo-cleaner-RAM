@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist "%~dp0RAM Cleaner.exe" (
    start "" "%~dp0RAM Cleaner.exe"
    exit /b
)

where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw "%~dp0ram_cleaner_gui.py"
    exit /b
)

where python >nul 2>nul
if errorlevel 1 (
    echo Python et RAM Cleaner.exe sont introuvables.
    pause
    exit /b 1
)
python "%~dp0ram_cleaner_gui.py"
pause
