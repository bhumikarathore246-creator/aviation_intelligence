@echo off
setlocal
cd /d "%~dp0"
title Aviation Intelligence Platform

set "PY="
where py >nul 2>nul && set "PY=py"
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY (
  echo Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/
  echo During installation, tick "Add Python to PATH", then run this file again.
  pause
  exit /b 1
)

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" || (
  echo Your Python is older than 3.10. Please install Python 3.10 or newer from https://www.python.org/downloads/
  pause
  exit /b 1
)

if not exist ".venv\Scripts\activate.bat" (
  echo Creating virtual environment...
  %PY% -m venv .venv || (echo Could not create the virtual environment. & pause & exit /b 1)
)
call ".venv\Scripts\activate.bat"

echo Installing required libraries...
python -m pip install --upgrade pip >nul 2>nul
python -m pip install -r requirements.txt || (echo Library installation failed. Check your internet connection. & pause & exit /b 1)

echo Starting Aviation Intelligence Platform at http://localhost:8501
python -m streamlit run app.py
pause
