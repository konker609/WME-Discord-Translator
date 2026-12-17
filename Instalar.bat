@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto deps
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
:deps
if not exist "glosario.json" copy "glosario.predeterminado.json" "glosario.json" >nul
if not exist "glosario.json" goto error
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error
".venv\Scripts\python.exe" setup_models.py
if errorlevel 1 goto error
echo Instalacion terminada. Abre Abrir.bat.
pause
exit /b 0
:error
echo No se pudo terminar la instalacion. Revisa el error anterior.
pause
exit /b 1
