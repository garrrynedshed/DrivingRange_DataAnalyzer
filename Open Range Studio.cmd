@echo off
setlocal
cd /d "%~dp0"
py -m range_studio.studio %*
if errorlevel 1 pause
