@echo off
rem Runs the 12 Abaqus/Standard jobs with a progress bar and writes ABAQUS_OUTPUT.zip in this folder.
if not exist "%~dp0run.ps1" (
  echo Extract the whole ZIP to a folder first, then start RUN_ABAQUS.bat from there.
  pause
  exit /b 1
)
where abaqus >nul 2>nul
if errorlevel 1 (
  echo The abaqus command was not found. Start this file from the Abaqus Command window.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1"
pause
