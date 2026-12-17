# WME Discord Translator

Traductor local español ↔ inglés para editores de Waze. Proyecto personal de konker609.

## Instalación en Windows
1. Descarga el [paquete completo 0.3.5](../../raw/main/updates/WME_Discord_Translator_v0.3.5_completo.zip) y extráelo en una carpeta nueva.
2. Si ya tenías una versión antigua, puedes copiar `config.json` y `glosario.json` a la nueva carpeta con el traductor cerrado.
3. Ejecuta únicamente `Abrir.bat`. Requiere Python 3.12 de 64 bits. La primera apertura prepara las dependencias y los modelos que falten y abre el traductor. Las siguientes aperturas no reinstalan nada.
4. Si ya usas el actualizador online de la 0.3.1 o 0.3.2, instala la nueva versión desde la aplicación sin descargar un ZIP manualmente.

`Instalar.bat` se mantiene temporalmente como acceso de compatibilidad; hace exactamente lo mismo que `Abrir.bat`.

El motor Argos Translate funciona de forma local sin Internet tras instalar los modelos. El programa solo consulta GitHub para comprobar y descargar actualizaciones. La aprobación es manual. No incluye credenciales ni datos de usuario. Los ajustes, glosario, entorno Python y modelos se conservan; si cambian las dependencias, será necesaria una instalación completa.

## Ejecutable de Windows

La aplicación genera localmente `WME Discord Translator.exe` con un icono propio al iniciar, si el compilador de .NET Framework está disponible. Este lanzador es ligero y utiliza la instalación existente. Si no puede generarse, `Abrir.bat` sigue funcionando y Ajustes permite reintentar. No se distribuye un ejecutable precompilado ni se requieren descargas adicionales de modelos.

## Apariencia

En Ajustes puedes elegir Claro, Oscuro, Grafito, Medianoche, Negro total o Automático (sigue el tema de Windows).

## Distribución
`updates/latest.json` indica la versión disponible, sus notas, tamaño y SHA-256. Los ZIP son versiones completas con archivos de aplicación. Cada publicación debe actualizar el manifiesto y el ZIP juntos después de ejecutar las pruebas. No se publican configuraciones personales, glosarios personalizados ni registros. El instalador solo copia archivos gestionados y guarda una copia anterior en `.updates/`.

## Pruebas
`python -m unittest discover -v`

La última comprobación local cubrió 68 pruebas con motor simulado y Tk en Linux. El propietario confirmó la actualización online con reinicio y la selección de temas en Windows. Las pruebas del compilador se simulan en Linux; queda por comprobar la compilación real y apertura del ejecutable en Windows.
