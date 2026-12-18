@echo off
rem PS5 AutoJB installer for Windows: creates .venv next to this file and installs the dependencies.
rem Double-click it, or run install.bat in a Command Prompt.
setlocal
cd /d "%~dp0"
set "APP=%~dp0oneclick-youtube-autojailbreak"
set "VENV=%~dp0.venv"
set "LOG=%TEMP%\ps5autojb-install.log"

rem 1. Python 3.10+ (3.12 preferred: every dependency has ready-built wheels for it)
set "PY="
for %%V in (3.12 3.13 3.11 3.10 3.14) do if not defined PY (py -%%V -c "pass" >nul 2>&1 && set "PY=py -%%V")
if not defined PY (python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=python")
if not defined PY (
  echo Python 3.10 or newer is needed. Install Python 3.12 from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" in the installer, then run install.bat again.
  pause
  exit /b 1
)
echo ==^> Using %PY%

rem 2. Virtual environment + dependencies (playdirector first, without its dependencies: see requirements.txt)
if not exist "%VENV%\Scripts\python.exe" (
  echo ==^> Creating %VENV%
  %PY% -m venv "%VENV%" || goto :fail
)
echo ==^> Installing dependencies (this can take a few minutes)
"%VENV%\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check --upgrade pip || goto :fail
"%VENV%\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check --no-deps playdirector==0.4.2 || goto :fail
rem pip warns that playdirector wants netifaces: expected, the script does not need it, so that warning is hidden.
"%VENV%\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r "%APP%\requirements.txt" >"%LOG%" 2>&1 || (type "%LOG%" & goto :fail)
findstr /v /c:"dependency resolver does not currently" /c:"requires netifaces" "%LOG%"
"%VENV%\Scripts\python.exe" -c "import sys; sys.path.insert(0, sys.argv[1]); import ps5_youtube" "%APP%" || goto :fail

echo.
echo ==^> Installed.
echo.
echo Next: double-click ps5.bat (or run it here) and choose 1 to pair, with the PS5 on.
echo Note: on Windows the PS5 can only be woken from rest mode (Bluetooth power-on from fully off is Linux only).
pause
exit /b 0

:fail
echo.
echo Install failed: see the messages above.
pause
exit /b 1
