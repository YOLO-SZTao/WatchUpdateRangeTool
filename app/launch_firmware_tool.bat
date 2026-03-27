@echo off
setlocal

cd /d "%~dp0"

where py >nul 2>nul
if %ERRORLEVEL%==0 (
  py -3 collect_firmware_ids_web.py --open-browser
  goto :eof
)

where python >nul 2>nul
if %ERRORLEVEL%==0 (
  python collect_firmware_ids_web.py --open-browser
  goto :eof
)

echo Python 3 was not found in PATH.
echo Please install Python 3 and make sure the "py" or "python" command is available.
pause
