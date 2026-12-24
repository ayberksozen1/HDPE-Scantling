@echo off
rem Shared bootstrap. The calling launcher owns SETLOCAL and the working directory.
if not defined PE100_LAUNCHER goto manual
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
set "OMP_NUM_THREADS=1"
set "OPENBLAS_NUM_THREADS=1"
set "MKL_NUM_THREADS=1"
set "NUMEXPR_NUM_THREADS=1"
set "VECLIB_MAXIMUM_THREADS=1"
set "BLIS_NUM_THREADS=1"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "PIP_NO_INPUT=1"
set "PE100_PY=.venv\Scripts\python.exe"
if not exist "requirements.txt" goto incomplete
if not exist "fe\fem.py" goto incomplete
if not exist "engine.py" goto incomplete
if exist "%PE100_PY%" goto existing
if exist ".venv" goto venvproblem

echo Locating 64-bit Python. Version 3.12 is recommended.
call :probe py -3.12
if defined PE100_BASE goto create
call :probe py -3.13
if defined PE100_BASE goto create
call :probe py -3.11
if defined PE100_BASE goto create
call :probe py -3.14
if defined PE100_BASE goto create
call :probe py -3.10
if defined PE100_BASE goto create
call :probe python
if not defined PE100_BASE goto nopython

:create
echo Creating a shared local Python environment in the extracted folder.
%PE100_BASE% -I -m venv ".venv"
if errorlevel 1 goto venvproblem

:existing
if not exist ".venv\pyvenv.cfg" goto venvproblem
"%PE100_PY%" -I -c "import struct,sys; sys.exit(0 if sys.prefix!=sys.base_prefix and struct.calcsize('P')==8 and sys.version_info[:2]>=(3,10) else 1)" >nul 2>&1
if errorlevel 1 goto venvproblem
call :packages >nul 2>&1
if not errorlevel 1 exit /b 0
echo Installing NumPy, SciPy and Matplotlib. The first setup needs internet access.
"%PE100_PY%" -I -m pip install --disable-pip-version-check --no-input -r "requirements.txt"
if errorlevel 1 goto pipproblem
call :packages
if errorlevel 1 goto pipproblem
exit /b 0

:packages
rem Reused environments must also meet the declared package versions.
"%PE100_PY%" -I -c "import sys,numpy,scipy,matplotlib; from importlib.metadata import version; from packaging.requirements import Requirement; reqs=(Requirement(s.strip()) for s in open('requirements.txt', encoding='utf-8') if s.strip() and not s.lstrip().startswith('#')); sys.exit(0 if all(version(r.name) in r.specifier for r in reqs) else 1)"
exit /b %errorlevel%

:probe
set "PE100_BASE="
%* -I -c "import struct,sys; sys.exit(0 if struct.calcsize('P')==8 and sys.version_info[:2]>=(3,10) else 1)" >nul 2>&1
if not errorlevel 1 set "PE100_BASE=%*"
exit /b 0

:manual
echo This file is a shared helper. Open the application BAT file in this folder.
exit /b 2

:incomplete
echo Package files are missing. Extract the entire ZIP into one writable folder.
exit /b 2

:nopython
echo No compatible 64-bit Python installation was found.
echo Install Python 3.12 x64, enable the Python launcher or add Python to PATH, then try again.
echo https://www.python.org/downloads/windows/
exit /b 3

:venvproblem
echo The local Python environment could not be created or opened.
echo Check Python and folder permissions. If you moved the folder, close all modules,
echo rename the .venv folder and run the same launcher again.
exit /b 4

:pipproblem
echo Could not install or import the required Python packages.
echo Check internet access and the error above, then run the same launcher again.
exit /b 5
