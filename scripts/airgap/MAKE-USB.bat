@echo off
setlocal
rem MAKE-USB.bat - run on the INTERNET PC. Put it in the USB folder (for example F:\STRATA-BUNDLE) and double-click.
rem It fetches the newest download scripts, then fills this folder with everything for the air-gapped PC.
set "ROOT=%~dp0"
set "ROOT=%ROOT:~0,-1%"
set "RAW=https://raw.githubusercontent.com/pyhgoshift/ai-auto-review/claude/air-gapped-llm-deployment-sjrycv/scripts/airgap"
echo.
echo  USB folder: %ROOT%
echo.
echo  1 = Everything (Strata + model 30 GB, document search, OpenCode, AI tools 3 GB)
echo  2 = Only OpenCode + AI tools (Strata and document search are already on the PC)
echo.
choice /c 12 /n /m "Type 1 or 2: "
set "PICK=%ERRORLEVEL%"
echo.
echo [0] Getting the newest scripts ...
for %%F in (download-strata-bundle.ps1 download-rag-addon.ps1 download-opencode.ps1 download-ai-tools.ps1 CHECK-USB.bat MAKE-USB.bat) do (
  powershell.exe -NoProfile -Command "Invoke-WebRequest -UseBasicParsing -Uri '%RAW%/%%F' -OutFile '%ROOT%\%%F.new'; Move-Item -Force '%ROOT%\%%F.new' '%ROOT%\%%F'" || goto :fail
)
if not exist "%ROOT%\tools" mkdir "%ROOT%\tools"
for %%F in (acceptance-test.ps1 TEST-AI.bat site-survey.ps1) do (
  powershell.exe -NoProfile -Command "Invoke-WebRequest -UseBasicParsing -Uri '%RAW%/%%F' -OutFile '%ROOT%\tools\%%F'" || goto :fail
)
if "%PICK%"=="1" (
  echo.
  echo [1] Strata app, engine and Qwen4 model ...
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\download-strata-bundle.ps1" -Root "%ROOT%" || goto :fail
  echo.
  echo [2] Document search: Ollama, AnythingLLM, bge-m3 - Ollama must be installed on THIS PC ...
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\download-rag-addon.ps1" -Root "%ROOT%" || goto :fail
)
echo.
echo [3] OpenCode ...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\download-opencode.ps1" -Root "%ROOT%" || goto :fail
echo.
echo [4] AI tools (about 3 GB) ...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\download-ai-tools.ps1" -Root "%ROOT%" || goto :fail
echo.
echo  ALL DONE. Next: double-click CHECK-USB.bat to check the USB.
echo.
pause
exit /b 0
:fail
echo.
echo  STOPPED: the step above failed. Take a photo of this window. Double-click MAKE-USB.bat again to resume.
echo.
pause
exit /b 1
