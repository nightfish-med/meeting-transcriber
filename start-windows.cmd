@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Create a Python 3.11/3.12 venv and install requirements.txt first.
  pause
  exit /b 1
)
.venv\Scripts\python.exe app.py
pause
