@echo off
rem Local test of the site before deploy.
rem   test.bat          build the site and start it
rem   test.bat nobuild  start without rebuilding (only Python code changed)
rem   test.bat reset    delete test accounts and orders, then start
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "VPY=.localtest\venv\Scripts\python.exe"
chcp 65001 >nul

set "PY=py -3"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1 || goto no_python
where npm >nul 2>&1 || goto no_node

if /i "%~1"=="reset" if exist ".localtest\data" rmdir /s /q ".localtest\data"

echo [1/3] Python packages
if not exist "%VPY%" %PY% -m venv .localtest\venv || goto fail
"%VPY%" -m pip install -q --disable-pip-version-check -r bot\requirements.txt || goto fail

if /i "%~1"=="nobuild" goto run

echo [2/3] Building the site
pushd web\app || goto fail
if exist "node_modules\.bin\react-scripts.cmd" goto build
call npm ci --no-audit --no-fund --loglevel=error || goto fail
:build
set "GENERATE_SOURCEMAP=false"
call npm run build || goto fail
popd

:run
echo [3/3] Starting
"%VPY%" test_local.py || goto fail
exit /b 0

:no_python
echo Python 3.9 or newer is required: https://www.python.org/downloads/
goto fail
:no_node
echo Node.js 20 or newer is required: https://nodejs.org/
:fail
echo.
echo FAILED. See the message above.
pause
exit /b 1
