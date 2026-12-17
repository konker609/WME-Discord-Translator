@echo off
REM Compatibilidad con accesos directos anteriores. Abrir.bat hace todo.
call "%~dp0Abrir.bat" %*
exit /b %errorlevel%
