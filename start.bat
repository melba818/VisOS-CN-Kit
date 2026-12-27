@echo off
setlocal
cd /d "%~dp0" || exit /b 1

REM The Windows Python launcher also works when python.exe is not on PATH.
py -3 -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto :py
python -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto :python
python3 -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto :python3
echo Python 3.10 or newer is required. Install it from https://www.python.org/
exit /b 1

:py
py -3 run.py %*
exit /b %errorlevel%
:python
python run.py %*
exit /b %errorlevel%
:python3
python3 run.py %*
exit /b %errorlevel%
