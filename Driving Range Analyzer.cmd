@echo off
setlocal
cd /d "%~dp0"
py driving_range_app.py
if errorlevel 1 pause
