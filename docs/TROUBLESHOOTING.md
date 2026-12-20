# Solución de problemas

## El organizador no detecta un capítulo

- Incluye el código en el nombre: `... S01E13 ...`.
- Para el Set 1, el nombre debe contener `Naruto 6b`, `7a`, etc.
- Para el Set 3 (Kakashi Gaiden), `Kakashi Gaiden 1a`, `2a` o `3a`.
- Para el Set 4 (Naruto Shippuden), `Naruto Shippuden 1a`, `3b`, `9c`, etc.
- Si el título no coincide, el organizador avisa y usa la numeración de set/parte.
- Para el resto de temporadas, usa `SxxEyy` o el título exacto.
- Comprueba que el archivo esté en `Inbox/`, en `Nuevos capitulos/` o dentro de una carpeta
  `Season XX/`.

## “Tamaño bajo” / archivo incompleto

El organizador compara con el tamaño de referencia del Set 1, del Set 3 y del Set 4. Si el archivo pesa menos
del 75%, lo manda a `Corruptos/` y no lo coloca. Vuelve a descargarlo completo. No uses versiones
comprimidas de baja calidad si quieres que pasen la verificación.

## “Estructura dañada”

`mkvmerge` encontró errores de contenedor o resincronizaciones. El archivo no es fiable: se mueve a
`Corruptos/`. Vuelve a descargarlo. Una reparación con remux puede recuperar parte, pero suele
perder calidad o fragmentos.

Si `mkvmerge` no está instalado, `verify` avisa y **omite** la comprobación de estructura en vez de
marcar todos los MKV como corruptos. Instala MKVToolNix y vuelve a ejecutar `verify`.

## `verify` dice que hay videos pendientes en Inbox

`verify` solo verifica la biblioteca (`Season XX/`). Si hay MKV completos en `Inbox/` o
`Nuevos capitulos/`, muestra “Hay N videos pendientes en Inbox; ejecuta organize”. No los mezcla
con la biblioteca. Ejecuta `organize` para colocarlos.

## “No verificado” u “Omitida”

- **No verificado**: falta `mkvmerge`, no hay espacio temporal o se agotó el tiempo. El archivo
  **no se mueve** a `Corruptos`; `verify` no lo cuenta como OK y devuelve código distinto de 0.
  Instala MKVToolNix, libera espacio o vuelve a ejecutar la comprobación.
- **Omitida**: se pasó `--no-structure`. Es una decisión explícita de no comprobar la estructura;
  no es un error.

## El MKV se queda en Inbox con un `.aria2` o como descarga activa

Es una descarga en curso. El organizador ignora `.aria2`, `.crdownload`, `.part` y `.partial` para no
mover un archivo a medias ni mandarlo a `Corruptos/`. Además, si Motrix está abierto, consulta su RPC
local y no toca las descargas activas, aunque Motrix 2.5.x no cree el `.aria2` clásico porque guarda
el progreso en SQLite. Espera a que termine la descarga.

## Sync da error de red, 403 o la descarga se cancela

- Usa la extensión de Motrix y empareja correctamente.
- Si capturas la URL manualmente, usa el **mismo User-Agent** del navegador que generó el enlace.
  `motrix-add` te avisa si falta.
- La URL firmada puede caducar o estar ligada a la IP/sesión. Vuelve a capturarla.
- Descarga un solo archivo a la vez; no descargues mientras juegas.
- Si la WiFi se reautentica, Motrix reanuda; un navegador suele cancelar.
- El AppImage de Motrix no tiene integración local; usa el paquete nativo o `motrix-add`.

## Motrix: “No pude conectar con Motrix”

- Abre Motrix antes de usar `motrix-add`.
- Comprueba el puerto RPC (por defecto 16800) y que Motrix esté en ejecución.
- En Linux, la configuración suele estar en `~/.config/Motrix/settings.json`.
- En Windows, `%APPDATA%\Motrix\settings.json`.
- En macOS, `~/Library/Application Support/Motrix/settings.json`.
- Si usas otra ruta, pasa `--settings` o define `MOTRIX_SETTINGS`.
- Prueba `python3 rebuild.py motrix-add --dry-run ...` para validar la ruta sin enviar la tarea.

## VLC reproduce en inglés

- Usa `python3 rebuild.py play`; el toolkit pasa `--audio-language=jpn,ja` a VLC.
- En VLC manual: **Audio → Pista de audio → Japonés**.
- En Preferencias → Audio → Idioma de audio preferido: `jpn`.

## No aparecen los subtítulos

- El `.spa.srt` debe estar junto al MKV y con el mismo nombre base.
- `python3 rebuild.py organize` copia el subtítulo si falta.
- En VLC: **Subtítulo → Añadir archivo de subtítulos**.
- En Jellyfin/Plex: el sufijo `.spa.srt` se detecta como español.
- Si hay subtítulos incrustados, elige la pista externa “Español” o el archivo `.spa.srt`.

## `verify --quarantine` no mueve un video sin subtítulo

Es intencionado: el video puede estar perfecto y solo faltar el `.spa.srt`. `--quarantine` mueve a
`Corruptos/` los archivos con tamaño o estructura dañados, y a `Duplicados/` los repetidos. Para
recuperar un subtítulo perdido, ejecuta `python3 rebuild.py organize`.

## La reproducción no sigue el orden

`play` usa el orden de `data/episodes.csv` (temporada y episodio), no el orden alfabético de los
nombres. Si un archivo no se reconoce, no entra en la lista; ejecuta `verify` para verlo.

## Duplicados y espacio

- `Duplicados/` y `Corruptos/` se pueden vaciar cuando ya no los necesites.
- El organizador no borra videos: los mueve.
- La verificación de estructura usa un temporal del mismo tamaño; necesita espacio libre.
- Si hay dos archivos para el mismo episodio, `verify` conserva el nombre canónico y, con
  `--quarantine`, mueve el otro a `Duplicados/`.

## “Permission denied” en Linux/macOS

- Asegúrate de que tu usuario sea dueño de la biblioteca:
  `sudo chown -R "$USER" "/ruta/a/rebuild-of-naruto-toolkit"`.
- No ejecutes `organize` con `sudo`; los archivos quedarían con otro propietario.
- En macOS, revisa **Ajustes del Sistema → Privacidad y seguridad** si el script o el reproductor
  están bloqueados.

## Los CSV/ORDEN no reflejan lo que tengo

```bash
python3 rebuild.py verify
```

`verify` vuelve a escribir `Mapa de episodios.csv`, `Mapa de origen - Set 1.csv`,
`ORDEN DE CAPITULOS.txt` y `Ver en orden.m3u` a partir de los videos que existen realmente en
`Season XX/`. No edites esos archivos a mano: se regeneran.

## ¿Cómo empiezo de cero?

Borra solo los archivos generados (`ORDEN DE CAPITULOS.txt`, `Mapa de episodios.csv`,
`Mapa de origen - Set 1.csv`, `Ver en orden.m3u`) y ejecuta `python3 rebuild.py init`.
No borres los MKV ni los subtítulos.

## `doctor` dice que falta algo

`doctor` no falla: muestra qué falta y el comando de instalación de tu sistema. Instala solo lo que
necesites; `mkvmerge`/`mkvpropedit` son muy recomendables, y VLC/mpv solo hacen falta para `play`.

## Real-Debrid

No soporta Sync.com. Su lista de hosters no incluye `sync.com` y el enlace de Sync es una vista de
carpeta, no un archivo directo. No es un problema de configuración.
