# WME Discord Translator

Traductor local español ↔ inglés para editores de Waze. Proyecto personal de konker609.

## Instalación en Windows
1. Descarga el [paquete de instalación inicial 0.3.1](../../raw/main/updates/WME_Discord_Translator_v0.3.1_completo.zip) (incluye actualizador online), extrae en una carpeta nueva.
2. Ejecuta `Instalar.bat` y luego `Abrir.bat`. Requiere Python 3.12 de 64 bits.
3. Al abrir el traductor, verás el aviso de la versión online 0.3.2: descarga e instala desde la aplicación.
4. Si ya tenías una versión antigua, puedes copiar `config.json` y `glosario.json` a la nueva carpeta con el traductor cerrado.

También puedes instalar directamente la [versión actual 0.3.2](../../raw/main/updates/WME_Discord_Translator_v0.3.2_completo.zip).

El motor Argos Translate funciona de forma local sin Internet tras instalar los modelos. El programa solo consulta GitHub para comprobar y descargar actualizaciones. La aprobación es manual. No incluye credenciales ni datos de usuario. Los ajustes, glosario, entorno Python y modelos se conservan; si cambian las dependencias, será necesaria una instalación completa.

## Distribución
`updates/latest.json` indica la versión disponible, sus notas, tamaño y SHA-256. Los ZIP son versiones completas con archivos de aplicación. Cada publicación debe actualizar el manifiesto y el ZIP juntos después de ejecutar las pruebas. No se publican configuraciones personales, glosarios personalizados ni registros. El instalador solo copia archivos gestionados y guarda una copia anterior en `.updates/`.

## Pruebas
`python -m unittest discover -v`

La última comprobación local cubrió 51 pruebas con motor simulado y Tk en Linux. La instalación, el reinicio automático y los modelos reales deben validarse en Windows.
