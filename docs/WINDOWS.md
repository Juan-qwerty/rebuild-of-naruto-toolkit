# Windows

## Instalar dependencias

PowerShell:

```powershell
winget install Python.Python.3.12
winget install MoritzBunkus.MKVToolNix
winget install VideoLAN.VLC
```

Motrix: descarga `Motrix-Setup-*.exe` desde
https://github.com/agalwood/Motrix/releases y ejecútalo. Ábrelo una vez para que cree su
configuración.

Cierra y abre la terminal después de `winget` para que el PATH se actualice.

Script de preparación:

```powershell
.\scripts\setup-windows.bat
.\scripts\setup-windows.ps1 -Install          # winget: Python, MKVToolNix y VLC
.\scripts\setup-windows.ps1 -InstallMotrix    # instalador oficial de Motrix
```

El script detecta `py -3` o `python` y usa el comando correcto al final; no asume que `py` exista.
Si usas el Python de Microsoft Store, el comando puede ser `python` en vez de `py -3`.

Si `winget` no está disponible, instala Python desde https://www.python.org/downloads/windows/
(marca **Add Python to PATH**), MKVToolNix desde https://mkvtoolnix.download/ y VLC desde
https://www.videolan.org/vlc/.

## Clonar y preparar

```powershell
git clone https://github.com/Juan-qwerty/rebuild-of-naruto-toolkit.git
cd rebuild-of-naruto-toolkit
py -3 rebuild.py doctor
py -3 rebuild.py init
```

Si no tienes `py`, usa `python`:

```powershell
python rebuild.py doctor
python rebuild.py init
```

## Descargar y organizar

1. En Motrix, pon la carpeta de descargas en `Inbox`.
2. Descarga los MKV (ver [`MOTRIX.md`](MOTRIX.md)). Mientras exista un `.aria2` al lado del MKV o
   Motrix lo tenga como descarga activa, el organizador no lo mueve.
3. Ejecuta:

```powershell
py -3 rebuild.py organize --dry-run
py -3 rebuild.py organize
py -3 rebuild.py verify
```

Si vienes del proyecto antiguo, el toolkit acepta `Nuevos capitulos` dentro de la biblioteca o como
carpeta hermana de `Rebuild of Naruto`. También puedes pasar `--inbox` explícitamente.

## Reproducir

```powershell
py -3 rebuild.py play
```

El script busca VLC en `C:\Program Files\VideoLAN\VLC\vlc.exe`, `C:\Program Files (x86)\...` o en
el PATH, y mpv en `C:\Program Files\mpv\mpv.exe` o en el PATH. Si usas otro reproductor:

```powershell
py -3 rebuild.py --player "D:\Herramientas\mpv\mpv.exe" play
```

El orden es el de los episodios, no el alfabético.

## Notas

- Windows Defender puede tardar en escanear MKV de 10–20 GB. Si notas lentitud al finalizar una
  descarga, añade una exclusión solo para la carpeta de la biblioteca (opción avanzada).
- Las rutas largas suelen estar bien; si Windows se queja, activa **Long paths** en Directiva de
  grupo.
- El proyecto antiguo usaba `Nuevos capitulos`; el toolkit acepta tanto `Inbox` como esa carpeta.
- El secreto RPC de Motrix está en `%APPDATA%\Motrix\settings.json`; no lo compartas.
