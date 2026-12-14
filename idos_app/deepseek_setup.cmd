@echo off
setlocal
start "" "%~dp0upgrade\.venv\Scripts\pythonw.exe" -B "%~dp0backend\deepseek_setup.py"
