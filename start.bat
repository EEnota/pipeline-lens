@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv || goto error
)
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto error
.venv\Scripts\python.exe start.py || goto error
exit /b
:error
echo Check Python 3.12 and internet access.
pause
