# Descargador de Música y Video

Un solo archivo `Descargador.exe` que ya trae todo dentro (yt-dlp, ffmpeg y Deno).
Lo copias a cualquier PC con Windows y funciona, sin instalar nada.

## Crear el .exe (solo se hace una vez, en una PC con Python)

1. Pon estos archivos juntos en una carpeta: `Descargador.py`, `motor.py`, `construir.py`, `construir.bat`.
2. Haz doble clic en `construir.bat`.
3. Espera unos minutos. La primera vez descarga ffmpeg y Deno (queda guardado en la carpeta `bin`).
4. Al terminar aparece `Descargador.exe` en la misma carpeta. Ese es el único archivo que necesitas.

Después de crearlo puedes borrar todo lo demás, si quieres. Conserva al menos `bin`, `Descargador.py`
y `motor.py` si más adelante quieres actualizar o cambiar algo.

## Actualizar yt-dlp

Cuando YouTube cambie y deje de descargar, vuelve a hacer doble clic en `construir.bat`.
Instala la última versión de yt-dlp y reconstruye el .exe (esta vez no vuelve a descargar ffmpeg).

## Uso

- Arriba a la derecha eliges **Música** o **Video**. Cada modo recuerda su carpeta y sus ajustes.
- Pega uno o varios enlaces (uno por línea) y pulsa **Descargar**.
- **Música:** formato (mp3, m4a, opus, flac, wav), calidad, metadatos y portada.
- **Video:** resolución, formato (mp4 o mkv), compatibilidad H.264, subtítulos, metadatos y portada.
- **Mostrar detalles** abre el registro de yt-dlp; se abre solo si hay un error.

Los ajustes se guardan en `.descargador_multimedia.json`, dentro de la carpeta de usuario de cada PC.

## Primera vez en una PC

La carpeta de descarga empieza vacía: al abrir el programa pide elegirla (una para música y otra para video,
al cambiar de modo por primera vez). Se recuerda para la próxima vez. Para volver a ese estado, borra el archivo
`.descargador_multimedia.json` de la carpeta de usuario de esa PC.

## Antivirus (falsos positivos)

`construir.bat` compila el "arranque" de PyInstaller desde el código fuente antes de crear el `.exe`.
El arranque precompilado es idéntico en miles de programas (algunos maliciosos) y los antivirus lo reconocen;
uno compilado en tu PC es distinto y suele reducir las detecciones.

- Necesita **Visual Studio Build Tools** con "Desarrollo para el escritorio con C++" (varios GB, se instala una vez).
  Si no lo tienes, el script ofrece instalarlo con winget; o bájalo de
  https://visualstudio.microsoft.com/visual-cpp-build-tools/
- La compilación se hace una sola vez y se recuerda (`bin\bootloader_compilado.txt`). Se repite sola si PyInstaller se actualiza.
- `python construir.py --bootloader` fuerza recompilarlo; `python construir.py --sin-bootloader` lo omite.
- Si algo falla, el script vuelve al PyInstaller normal y pregunta si quieres continuar.
- No hay garantía total: si aun así lo marcan, sube el `.exe` a virustotal.com y reporta el falso positivo al fabricante.

## Notas

- El .exe pesa bastante (más de 100 MB) porque lleva ffmpeg y Deno dentro.
- Algunos antivirus marcan como sospechosos los .exe hechos con PyInstaller. Es un falso positivo común.
- La primera vez que lo abres puede tardar unos segundos en arrancar, porque se descomprime en una carpeta temporal.
- Los archivos de la versión web anterior (`index.html`, `server.js`, `iniciar.bat`) ya no hacen falta.
