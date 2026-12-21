@echo off
cd /d "%~dp0"
"venv\Scripts\python.exe" send_reminders.py >> reminders_task.log 2>&1
