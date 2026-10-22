@echo off
setlocal
title IDOS
echo IDOS: http://127.0.0.1:8011/
echo Starting IDOS in the background...
"%~dp0upgrade\.venv\Scripts\python.exe" "%~dp0start_background.py"
pause
