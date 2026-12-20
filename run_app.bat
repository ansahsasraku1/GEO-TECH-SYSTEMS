@echo off
cd /d "%~dp0"
echo Checking packages (first run after an update can take a minute)...
".\venv\Scripts\python.exe" -m pip install -q -r requirements.txt
echo Starting GEO-TECH app... close this window to stop it.
".\venv\Scripts\python.exe" -m streamlit run app.py
pause
