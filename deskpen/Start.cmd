@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto setup
for %%P in ("py -3.12" "py -3.11" "py -3.13" "python") do (
  %%~P -c "import sys,struct;sys.exit(not ((3,11) <= sys.version_info[:2] <= (3,13) and struct.calcsize('P')==8))" >nul 2>&1
  if not errorlevel 1 (
    %%~P -m venv .venv
    if errorlevel 1 goto fail
    goto setup
  )
)
echo Install 64-bit Python 3.11, 3.12 or 3.13 from python.org and enable Add Python to PATH.
goto fail
:setup
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import cv2, psutil, win32gui, win32api, win32process, numpy, PySide6.QtWidgets, PySide6.QtMultimedia, av" >nul 2>&1
if errorlevel 1 (
  if /I "%DESKPEN_SOURCE%"=="pypi" goto official
  echo Installing DeskPen packages from Runflare Iran...
  set "PIP_CONFIG_FILE=NUL"
  set "PIP_EXTRA_INDEX_URL="
  set "PIP_FIND_LINKS="
  set "PIP_NO_INDEX="
  "%PY%" -m pip --isolated --disable-pip-version-check install --index-url https://mirror-pypi.runflare.com/simple/ --timeout 90 --retries 3 --only-binary=:all: -r requirements.txt
  if errorlevel 1 goto fail
)
goto launch
:official
"%PY%" -m pip --isolated install --only-binary=:all: --index-url https://pypi.org/simple/ -r requirements.txt
if errorlevel 1 goto fail
:launch
if /I "%~1"=="--fa" (
  "%PY%" DeskPen.py --fa
) else (
  "%PY%" DeskPen.py --en
)
if errorlevel 1 goto fail
exit /b 0
:fail
echo Please check the message above.
pause
exit /b 1
