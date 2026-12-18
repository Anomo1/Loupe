@echo off
rem Loupe setup: makes a Python environment, installs PyTorch (GPU build when an NVIDIA card is found)
rem and the other parts, then builds Loupe.exe and a desktop shortcut. Run it once; run it again to update.
setlocal
cd /d "%~dp0"
set PY=
for %%V in (3.12 3.11 3.10) do if not defined PY (py -%%V -c "1" >nul 2>nul && set PY=py -%%V)
if not defined PY (python -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,12) else 1)" >nul 2>nul && set PY=python)
if not defined PY (
  echo Loupe needs Python 3.10, 3.11 or 3.12 from python.org. Install it, then run setup.cmd again.
  pause
  exit /b 1
)
if not exist venv\Scripts\python.exe (
  echo Making the Python environment...
  %PY% -m venv venv || goto :fail
)
venv\Scripts\python -m pip install --upgrade pip >nul
nvidia-smi >nul 2>nul
if %ERRORLEVEL%==0 (
  echo NVIDIA card found: installing the GPU build of PyTorch...
  venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cu126 || goto :fail
) else (
  echo No NVIDIA card found: installing the CPU build of PyTorch. Matching is slower but works.
  venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu || goto :fail
)
echo Installing the other parts...
venv\Scripts\python -m pip install -r requirements.txt || goto :fail
call launcher\build.cmd || goto :fail
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Loupe.lnk'); $s.TargetPath='%CD%\Loupe.exe'; $s.WorkingDirectory='%CD%'; $s.IconLocation='%CD%\loupe\ui\loupe.ico'; $s.Save()"
echo.
echo Done. Start Loupe from the desktop shortcut or run.cmd.
echo The first start downloads the matching model (about 1.7 GB) once.
pause
exit /b 0
:fail
echo Setup stopped on an error. Read the lines above, fix it, and run setup.cmd again.
pause
exit /b 1
