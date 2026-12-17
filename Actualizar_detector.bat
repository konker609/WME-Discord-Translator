@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo No se encuentra el entorno virtual del traductor. Extrae estos archivos en su carpeta original.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install lingua-language-detector==2.1.1
if errorlevel 1 goto error
".venv\Scripts\python.exe" -c "from lingua import Language, LanguageDetectorBuilder; d=LanguageDetectorBuilder.from_languages(Language.ENGLISH,Language.SPANISH).build(); print(d.detect_language_of('La ventana de scripts no esta traducida.'))"
if errorlevel 1 goto error
echo Detector instalado. Abre Abrir.bat.
pause
exit /b 0
:error
echo No se pudo instalar o comprobar el detector. Puedes seguir usando los modos manuales.
pause
exit /b 1
