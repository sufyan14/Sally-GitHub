@echo off
cd /d "%~dp0"
py -3.12 --version >nul 2>&1 || (echo Please install Python 3.12 from python.org first. & pause & exit /b 1)
if not exist venv py -3.12 -m venv venv || (pause & exit /b 1)
echo Installing packages. This takes a few minutes.
venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt || (pause & exit /b 1)
venv\Scripts\python.exe download_models.py || (pause & exit /b 1)
if not exist .env copy .env.example .env >nul
echo.
echo Done. Put your free API keys in the .env file, then double-click "Start Sally".
if not "%1"=="/quiet" (start notepad .env & pause)
