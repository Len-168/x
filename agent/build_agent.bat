@echo off
rem Build mb-agent.exe for x64 POS PCs. Works from \\Mac\Home\... (pushd maps a drive letter).
pushd "%~dp0"

rem Pick an x64 Python: try Python install manager tags first, then plain python
set PY=
for %%V in (3.14-64 3.13-64 3.12-64) do (
  if not defined PY ( py -V:%%V -c "import sys" >nul 2>&1 && set "PY=py -V:%%V" )
)
if not defined PY set "PY=python"

for /f %%A in ('%PY% -c "import platform; print(platform.machine())"') do set ARCH=%%A
echo Python: %PY%   Arch: %ARCH%
if /I not "%ARCH%"=="AMD64" (
  echo.
  echo ERROR: This Python is %ARCH%. The exe would NOT run on Intel/AMD POS PCs.
  echo Install x64 Python:   py install 3.14-64
  echo   or download "Windows installer (64-bit)" from python.org
  popd & pause & exit /b 1
)

%PY% -m pip install --upgrade pyinstaller || (popd & pause & exit /b 1)
%PY% -m PyInstaller --noconfirm --onefile --name mb-agent --uac-admin ^
  --distpath "%TEMP%\mbdist" --workpath "%TEMP%\mbbuild" --specpath "%TEMP%\mbbuild" agent.py || (popd & pause & exit /b 1)

if not exist dist mkdir dist
copy /Y "%TEMP%\mbdist\mb-agent.exe" dist\ >nul
copy /Y agent_config.json dist\ >nul
echo.
echo DONE: %CD%\dist\mb-agent.exe
popd
pause
