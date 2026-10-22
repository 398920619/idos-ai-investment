@echo off
setlocal
"%~dp0upgrade\.venv\Scripts\python.exe" "%~dp0service_supervisor.py" --stop
