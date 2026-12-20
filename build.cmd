@echo off
setlocal
pushd "%~dp0" || exit /b 1
if /I "%VSCMD_ARG_TGT_ARCH%"=="x64" goto run
set "FINDER=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%FINDER%" goto mingw
for /f "usebackq tokens=*" %%V in (`"%FINDER%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSROOT=%%V"
if not defined VSROOT goto mingw
call "%VSROOT%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 goto mingw
:run
where cl.exe >nul 2>nul && goto interpreter
:mingw
where g++.exe >nul 2>nul || if exist "..\..\w64devkit\bin\g++.exe" set "PATH=%~dp0..\..\w64devkit\bin;%PATH%"
:interpreter
py -3 -V >nul 2>nul
if errorlevel 1 goto python
py -3 modkit.py %*
goto finish
:python
python modkit.py %*
:finish
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
