@echo off
setlocal
cd /d "%~dp0"
set "JARVIS_PY="
py -3 -c "import sys, tkinter; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if not errorlevel 1 set "JARVIS_PY=py -3"
if defined JARVIS_PY goto ready
python -c "import sys, tkinter; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if not errorlevel 1 set "JARVIS_PY=python"
if defined JARVIS_PY goto ready
echo.
echo Jarvis needs Python 3.10 or newer with Tcl/Tk.
echo Get the normal Windows installer from https://www.python.org/downloads/windows/
echo During installation enable "Add python.exe to PATH" and Tcl/Tk.
echo Then close this window and double-click START-JARVIS.bat again.
echo No pip packages are required.
echo.
pause
exit /b 1
:ready
if /i "%~1"=="check" goto check
if /i "%~1"=="diagnose" goto diagnose
%JARVIS_PY% jarvis.py
if errorlevel 1 (
  echo.
  echo Jarvis could not start. Keep the error above and run DIAGNOSE.bat.
  pause
  exit /b 1
)
exit /b 0
:check
echo.
echo Python and Tkinter are ready. No additional packages are needed.
echo Double-click START-JARVIS.bat to open your assistant.
echo Choose AI Settings to configure Grok, Groq, Gemini or Ollama.
echo.
pause
exit /b 0
:diagnose
%JARVIS_PY% diagnose.py
pause
