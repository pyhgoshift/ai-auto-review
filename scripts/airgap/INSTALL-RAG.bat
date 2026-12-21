@echo off
rem Double-click to install the document-search parts (runs install-rag.ps1 next to this file).
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-rag.ps1"
echo.
pause
