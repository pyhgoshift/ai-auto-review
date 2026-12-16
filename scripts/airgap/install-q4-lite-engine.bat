@echo off
rem Installs the Qwen4-35B-A3B engine (strata-q4-lite) from the file next to this .bat, with no network.
rem Strata 0.2.32 needs this second engine for Qwen4-35B-A3B; the first-run card only installs the main engine.
rem Uses the Control that ships inside the Strata app ("components install-file": signature and every file are checked).
setlocal
set "HERE=%~dp0"
set "PKG13=%HERE%strata-q4-lite-0.1.81-windows-x86_64-cuda-cuda13.tar.gz"
set "PKG12=%HERE%backup-cuda12\strata-q4-lite-0.1.81-windows-x86_64-cuda-cuda12.tar.gz"

set "CTL=%LOCALAPPDATA%\Programs\Strata\control"
if exist "%CTL%\strata.py" goto found
set "CTL="
for /f "delims=" %%F in ('dir /s /b "%LOCALAPPDATA%\Programs\Strata\strata.py" 2^>nul') do if not defined CTL set "CTL=%%~dpF"
if not defined CTL for /f "delims=" %%F in ('dir /s /b "%LOCALAPPDATA%\Strata\strata.py" 2^>nul') do if not defined CTL set "CTL=%%~dpF"
if not defined CTL (
  echo [FAIL] Strata Control was not found. Is the Strata app installed for this user?
  goto end
)
:found
if "%CTL:~-1%"=="\" set "CTL=%CTL:~0,-1%"
set "PY=%CTL%\python\python.exe"
if not exist "%PY%" (
  echo [FAIL] %PY% not found.
  goto end
)
echo Control: %CTL%
echo.
if "%~1"=="cuda12" goto try12
echo === Installing %PKG13% ===
"%PY%" "%CTL%\strata.py" components install-file "%PKG13%"
if not errorlevel 1 goto ok
echo.
echo [WARN] The CUDA 13 package failed. Trying the CUDA 12 backup...
:try12
echo === Installing %PKG12% ===
"%PY%" "%CTL%\strata.py" components install-file "%PKG12%"
if not errorlevel 1 goto ok
echo.
echo [FAIL] The engine was not installed. Take a photo of this window.
goto end
:ok
echo.
echo [OK] Qwen4-35B-A3B engine installed. Open Strata again and press Continue on the model screen.
:end
echo.
pause
