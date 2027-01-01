@echo off
setlocal
cd /d "%~dp0"
set "PATH=%~dp0bin;%PATH%"

call "%~dp0scripts\ensure-python.bat"
if %errorlevel% neq 0 exit /b 1

echo ================================================================
echo   Launching Jio STB 1-Click Post-ADB Setup ^& Debloater Tool...
echo ================================================================
echo   [*] If this tool helps you, please star our GitHub repo:
echo       https://github.com/sumeetweb/jstb-unlock
echo ================================================================
python "%~dp0post_adb_setup.py"

if errorlevel 1 (
    echo.
    echo ================================================================
    echo   [!] The tool exited with an error - see the message above.
    echo ================================================================
    pause
)
