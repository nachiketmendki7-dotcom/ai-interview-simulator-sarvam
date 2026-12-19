@echo off
cd /d "%~dp0"

where python >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo Python is not installed or not in PATH.
    echo Please install Python 3.10+ from https://www.python.org/downloads/ and check "Add Python to PATH".
    pause
    exit /b 1
)

if not exist "venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv venv
    if %ERRORLEVEL% NEQ 0 (
        echo Failed to create virtual environment. Make sure real Python 3.10+ is installed, not the Microsoft Store stub.
        pause
        exit /b 1
    )
)

echo Installing/updating dependencies...
call venv\Scripts\activate.bat
pip install -r requirements.txt

echo Starting AI Interview Simulator...
streamlit run interview_app.py
pause
