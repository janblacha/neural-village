@echo off
rem Double-click this file to run the village simulation and open the report.
rem Extra options can be added after the name, e.g.:  run_simulation.bat --years 60 --seed 7
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo First run: setting up a private Python environment, this takes a minute...
    python -m venv .venv
    if errorlevel 1 goto :nopython
    ".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check numpy
    if errorlevel 1 goto :error
)

rem Numba makes the simulation several times faster. Without it, everything still works, only slower.
".venv\Scripts\python.exe" -c "import numba" >nul 2>&1
if errorlevel 1 (
    echo Installing the speed-up package, only needed once...
    ".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check --only-binary :all: numba
)

".venv\Scripts\python.exe" run_simulation.py --open %*
if errorlevel 1 goto :error
echo.
pause
exit /b 0

:nopython
echo.
echo Python 3 was not found. Install it from https://www.python.org/downloads/ and try again.
pause
exit /b 1

:error
echo.
echo Something went wrong, see the messages above.
pause
exit /b 1
