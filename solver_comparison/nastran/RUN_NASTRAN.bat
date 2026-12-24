@echo off
rem Runs the 12 Simcenter Nastran jobs and writes NASTRAN_RESULTS.csv and NASTRAN_FIELDS.zip in this folder.
rem To choose the installation yourself, add  -Nastran "full path of nastran.exe"  to the powershell line.
if not exist "%~dp0run.ps1" (
  echo Extract the whole ZIP to a folder first, then start RUN_NASTRAN.bat from there.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1"
pause
