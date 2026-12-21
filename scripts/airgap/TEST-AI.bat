@echo off
rem Double-click AFTER installing: Strata open with the model loaded, Ollama running. Checks that the AI works.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0acceptance-test.ps1"
echo.
pause
