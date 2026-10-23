@echo off
setlocal
title IDOS
echo Starting IDOS in the background...
"%~dp0upgrade\.venv\Scripts\python.exe" "%~dp0start_background.py" %*
pause
