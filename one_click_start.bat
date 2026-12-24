@echo off
setlocal
cd /d "%~dp0"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0one_click_start.ps1" %*
set "setup_exit=%errorlevel%"
if not "%setup_exit%"=="0" if "%~1"=="" pause
exit /b %setup_exit%
