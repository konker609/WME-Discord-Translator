@echo off
setlocal
cd /d "%~dp0"
REM Single launch entry point. Install only when the environment is incomplete.
if exist ".venv\Scripts\python.exe" if exist ".venv\Scripts\pythonw.exe" (
  ".venv\Scripts\python.exe" -c "import sys; assert sys.version_info[:2] in ((3,11),(3,12)) and sys.maxsize > 2**32" >nul 2>&1
  if not errorlevel 1 goto launch
)
echo Preparando el entorno del traductor...
py -3.12 -c "import sys; assert sys.maxsize > 2**32" >nul 2>&1
if not errorlevel 1 (
  py -3.12 -m venv .venv
  goto check
)
python3.12 -c "import sys; assert sys.version_info[:2]==(3,12) and sys.maxsize > 2**32" >nul 2>&1
if not errorlevel 1 (
  python3.12 -m venv .venv
  goto check
)
python -c "import sys; assert sys.version_info[:2]==(3,12) and sys.maxsize > 2**32" >nul 2>&1
if not errorlevel 1 (
  python -m venv .venv
  goto check
)
py -3.11 -c "import sys; assert sys.maxsize > 2**32" >nul 2>&1
if not errorlevel 1 (
  py -3.11 -m venv .venv
  goto check
)
echo Instala Python 3.12 de 64 bits ^(Microsoft Store o python.org^).
pause
exit /b 1
:check
if errorlevel 1 goto error
:launch
if not exist ".venv\Scripts\pythonw.exe" goto error
".venv\Scripts\python.exe" "%~dp0launcher.py" %*
if errorlevel 1 goto error
exit /b 0
:error
echo.
echo No se pudo preparar o abrir el traductor. Revisa el error anterior.
pause
exit /b 1
