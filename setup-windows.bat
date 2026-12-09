@echo off
setlocal
cd /d %~dp0
if not exist backend\.venv (
  py -3.11 -m venv backend\.venv
  if errorlevel 1 py -m venv backend\.venv
)
call backend\.venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
call deactivate
npm install
pause
