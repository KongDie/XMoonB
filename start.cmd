@echo off
setlocal
pushd "%~dp0" || exit /b 1
if exist "out\XMoonB.Runtime.dll" goto run
call build.cmd build
if errorlevel 1 exit /b 1
:run
py -3 -V >nul 2>nul
if errorlevel 1 goto fallback
py -3 launcher.py --gui %*
goto finish
:fallback
python launcher.py --gui %*
:finish
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
