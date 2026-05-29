@echo off
REM Phantom Limb - Deleted Evidence Reconstructor - One-Click Run Script (Windows)
REM ==============================================================================

echo.
echo   Phantom Limb - Deleted Evidence Reconstructor
echo   ===============================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Please install Python 3.9+
    pause
    exit /b 1
)

REM Create virtual environment if it doesn't exist
if not exist "venv" (
    echo Creating virtual environment...
    python -m venv venv
)

REM Activate
call venv\Scripts\activate.bat

REM Run Phantom Limb with all provided arguments, or show help
if "%~1"=="" (
    echo.
    echo Usage: run.bat [OPTIONS]
    echo.
    echo Quick Start:
    echo   run.bat --mft-csv MFT.csv --usn-csv J.csv
    echo   run.bat --mft-csv MFT.csv --recycle-bin .\RecycleBin\
    echo   run.bat --help
    echo.
    python -m phantom --help
) else (
    python -m phantom %*
)

pause
