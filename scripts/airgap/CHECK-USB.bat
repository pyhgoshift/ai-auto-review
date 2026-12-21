@echo off
setlocal
rem CHECK-USB.bat - double-click on either PC. Checks every file in this USB folder against its hash list.
set "ROOT=%~dp0"
set "ROOT=%ROOT:~0,-1%"
set "BAD=0"
echo.
echo  Checking %ROOT% ...
if exist "%ROOT%\1-app" (
  echo.
  echo [Strata + model] takes a few minutes ...
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\download-strata-bundle.ps1" -Root "%ROOT%" -VerifyOnly || set "BAD=1"
)
if exist "%ROOT%\6-rag" (
  echo.
  echo [Document search]
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\download-rag-addon.ps1" -Root "%ROOT%" -VerifyOnly || set "BAD=1"
)
if exist "%ROOT%\7-opencode" (
  echo.
  echo [OpenCode]
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\download-opencode.ps1" -Root "%ROOT%" -VerifyOnly || set "BAD=1"
)
if exist "%ROOT%\8-ai-tools" (
  echo.
  echo [AI tools]
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\download-ai-tools.ps1" -Root "%ROOT%" -VerifyOnly || set "BAD=1"
)
echo.
if "%BAD%"=="0" (echo  RESULT: ALL OK) else (echo  RESULT: SOMETHING IS WRONG - see the red lines above)
echo.
pause
