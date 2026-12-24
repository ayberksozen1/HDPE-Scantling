@echo off
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -Command "Write-Host 'Research use only. Results may contain errors. Do not use for production or construction.' -ForegroundColor Red" 2>nul || echo Research use only. Results may contain errors. Do not use for production or construction.
setlocal EnableExtensions DisableDelayedExpansion
set "PE100_LAUNCHER=HDPE_STUDIES"
pushd "%~dp0" || goto nofolder
if not exist ".\PE100_SETUP.cmd" goto incomplete
if not exist "batch_window.py" goto incomplete
if not exist "batch_process.py" goto incomplete
if not exist "run.py" goto incomplete
if not exist "study.py" goto incomplete
call ".\PE100_SETUP.cmd"
set "PE100_RC=%errorlevel%"
if not "%PE100_RC%"=="0" goto done
echo Opening HDPE Studies. Choose a study and click Start to run it.
echo Local panel analysis for 6-24 m sheet-built HDPE monohulls.
echo Excludes rotationally moulded boats and whole-hull analysis.
echo Keep this window open while you use HDPE Studies.
"%PE100_PY%" -u "batch_window.py"
set "PE100_RC=%errorlevel%"
if "%PE100_RC%"=="130" set "PE100_RC=0"
if "%PE100_RC%"=="4" goto handled
goto done

:handled
popd
exit /b %PE100_RC%

:incomplete
echo Package files are missing. Extract the entire ZIP into one writable folder.
set "PE100_RC=2"

:done
popd
goto finish

:nofolder
echo Could not open the package folder. Extract the ZIP before starting.
set "PE100_RC=2"

:finish
if not "%PE100_RC%"=="0" echo The module stopped with code %PE100_RC%. Check the messages above.
if not "%PE100_RC%"=="0" if not defined CI if not defined PE100_NO_PAUSE pause
exit /b %PE100_RC%
