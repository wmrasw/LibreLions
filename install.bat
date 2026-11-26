@echo off
setlocal
cd /d "%~dp0"
echo == LibreLions dependency installer ==
python -m pip install --upgrade pip
python -m pip install "PySide6-Essentials>=6.11" "loguru>=0.7" colorama
python -m pip install --no-deps "pyhuskarui>=0.7.0" "win32-setctime>=1.2"
echo.
echo Done. Run start.bat to launch LibreLions.
pause
