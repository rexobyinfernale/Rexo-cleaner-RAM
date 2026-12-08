@echo off
chcp 65001 >nul
cd /d "%~dp0"
title RAM Cleaner - console
where python >nul 2>nul
if errorlevel 1 (
    echo Python n'est pas installe ou pas dans le PATH.
    pause
    exit /b 1
)
python "%~dp0ram_cleaner.py" %*
echo.
pause
