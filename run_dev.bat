@echo off
REM Chay BAN SUA CODE song song voi ban .exe dang lam viec (xem core\che_do.py).
REM Giu cua so den nay de doc loi.
cd /d "%~dp0"
set "LVC_DEV=1"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
    echo Chua co .venv. Tao bang hai lenh:
    echo    py -3.13 -m venv .venv
    echo    .venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)
".venv\Scripts\python.exe" main.py
if errorlevel 1 pause
