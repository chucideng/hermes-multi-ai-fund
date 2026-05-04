@echo off
setlocal
cd /d "%~dp0"
wsl bash -lc "cd '%CD:\=/%' && chmod +x start.sh && ./start.sh"
