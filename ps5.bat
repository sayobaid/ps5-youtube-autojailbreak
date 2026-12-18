@echo off
rem PS5 AutoJB for Windows (run install.bat first).
rem   ps5.bat              a menu: pair, power on + jailbreak, status, rest mode
rem   ps5.bat <args...>    run the script directly, e.g. ps5.bat --pair, ps5.bat run, ps5.bat status, ps5.bat --help
setlocal
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
set "SCRIPT=%~dp0oneclick-youtube-autojailbreak\ps5_youtube.py"
if not exist "%PY%" (
  echo Not installed yet: run install.bat first.
  pause
  exit /b 1
)
if not defined PS5_AUTO_YT_DIR set "PS5_AUTO_YT_DIR=%USERPROFILE%\.ps5-auto-yt-jailbreak"
set "PS5_AUTO_YT_CMD=ps5.bat"
set "PS5_AUTO_YT_RUN_HINT=ps5.bat run"
set "PYTHONUTF8=1"

if "%~1"=="" goto :menu
"%PY%" "%SCRIPT%" %*
exit /b %errorlevel%

:menu
echo.
echo   PS5 AutoJB
echo   1. Pair - first time only, with the PS5 on
echo   2. Power on + jailbreak
echo   3. Status - on, rest mode or off
echo   4. Rest mode
echo   5. Open YouTube anyway - if the jailbreak is not answering
echo   6. Quit
echo.
choice /c 123456 /n /m "Choose 1-6: "
set "C=%errorlevel%"
if "%C%"=="6" exit /b 0
if "%C%"=="1" "%PY%" "%SCRIPT%" --pair
if "%C%"=="2" "%PY%" "%SCRIPT%"
if "%C%"=="3" "%PY%" "%SCRIPT%" status
if "%C%"=="4" "%PY%" "%SCRIPT%" off
if "%C%"=="5" "%PY%" "%SCRIPT%" --youtube always
echo.
pause
goto :menu
