@echo off
REM Chay toan bo test. An toan: khong vao mang, khong dung acc / du lieu that (tests\conftest.py).
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
".venv\Scripts\python.exe" -m pytest %*
if errorlevel 1 (echo. & echo CO TEST HONG.) else (echo. & echo TAT CA DAT.)
pause
