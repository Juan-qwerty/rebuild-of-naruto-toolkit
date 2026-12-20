# Rebuild of Naruto Toolkit

Herramienta multiplataforma para **organizar, verificar y reproducir** los episodios del fan edit
*Rebuild of Naruto* con **audio japonés** y **subtítulos en español**.

No incluye videos. Incluye los **74 subtítulos en español** y los datos de los episodios para que
puedas organizar tus propios MKV. Funciona en Windows, Linux (CachyOS/Arch, Debian/Ubuntu, Fedora)
y macOS; el único requisito obligatorio es Python 3.10 o superior.

> **Aviso:** es un fan edit no oficial. No está afiliado a Naruto, Shueisha, Studio Pierrot ni TV
> Tokyo. Lee `NOTICE.md` antes de compartir el repo.

## Qué hace

- Reconoce el **Set 1** (`Naruto 1a`..`7d`), el **Set 3** (`Kakashi Gaiden 1a`..`3a`) y el
  **Set 4** (`Naruto Shippuden 1a`..`9c`).
- También reconoce `S01E02`, `1x02` y títulos.
- Ignora las descargas en curso (`.aria2`, `.crdownload`, `.part`, `.partial`) y consulta el RPC de Motrix para no mover descargas activas.
- Comprueba el **tamaño esperado** y la **estructura Matroska** antes de colocar un capítulo.
- Copia el subtítulo español al lado del video.
- Marca el **audio japonés** como pista predeterminada con `mkvpropedit`.
- Manda duplicados a `Duplicados/` y archivos dañados a `Corruptos/`.
- Genera `ORDEN DE CAPITULOS.txt`, `Mapa de episodios.csv`, `Mapa de origen - Set 1.csv` y
  `Ver en orden.m3u` a partir de lo que hay realmente en la biblioteca.
- Verifica toda la biblioteca cuando quieras.
- Reproduce en orden con VLC o mpv con japonés + español.
- Puede añadir una URL directa a **Motrix** por su API local.

## Requisitos

| Dependencia | Para qué | ¿Obligatoria? |
|---|---|---|
| Python 3.10+ | Ejecutar `rebuild.py` | Sí |
| MKVToolNix (`mkvmerge`, `mkvpropedit`) | Verificar estructura y marcar audio | Muy recomendada |
| VLC o mpv | Reproducir | Para `play` |
| Motrix | Descargar con varias conexiones | Recomendada |
| Git | Clonar el repo | Opcional (también vale un ZIP) |

El toolkit usa solo la biblioteca estándar de Python: no hay `pip install` ni dependencias externas.
Si no tienes Git, descarga el ZIP desde la página del repo y descomprímelo.

## MKVToolNix portable

Si `mkvmerge`/`mkvpropedit` no están en el PATH, puedes copiar la carpeta portable a
`tools/MKVToolNix/` o `Herramientas/MKVToolNix/` (ambas están ignoradas por git). También puedes
definir las variables de entorno:

```powershell
$env:MKVMERGE = "D:\Herramientas\MKVToolNix\mkvmerge.exe"
$env:MKVPROPEDIT = "D:\Herramientas\MKVToolNix\mkvpropedit.exe"
```

```bash
export MKVMERGE="$HOME/Herramientas/MKVToolNix/mkvmerge"
export MKVPROPEDIT="$HOME/Herramientas/MKVToolNix/mkvpropedit"
```

O pasar las rutas como opciones globales, **antes** del subcomando:

```bash
python3 rebuild.py --mkvmerge "/ruta/a/mkvmerge" --mkvpropedit "/ruta/a/mkvpropedit" organize
```

## Inicio rápido

### Windows

```powershell
winget install Python.Python.3.12
winget install MoritzBunkus.MKVToolNix
winget install VideoLAN.VLC

git clone https://github.com/Juan-qwerty/rebuild-of-naruto-toolkit.git
cd rebuild-of-naruto-toolkit
.\scripts\setup-windows.bat
```

Cierra y abre la terminal después de `winget` para que el PATH se actualice. El script detecta
`py -3` o `python`, comprueba dependencias y llama a `doctor`. Opciones:

```powershell
.\scripts\setup-windows.ps1 -Install          # instala Python/MKVToolNix/VLC con winget
.\scripts\setup-windows.ps1 -InstallMotrix    # descarga el instalador oficial de Motrix
```

Si `py` no existe, usa `python` en todos los comandos:

```powershell
python rebuild.py doctor
python rebuild.py init
```

### CachyOS / Arch Linux

```bash
sudo pacman -S --needed python mkvtoolnix-cli vlc

git clone https://github.com/Juan-qwerty/rebuild-of-naruto-toolkit.git
cd rebuild-of-naruto-toolkit
./scripts/setup-linux.sh
```

Motrix: descarga el paquete `.pacman` del release oficial o deja que el script lo haga:

```bash
./scripts/setup-linux.sh --install-motrix
```

### Debian / Ubuntu

```bash
sudo apt update
sudo apt install python3 mkvtoolnix vlc

git clone https://github.com/Juan-qwerty/rebuild-of-naruto-toolkit.git
cd rebuild-of-naruto-toolkit
./scripts/setup-linux.sh
```

Motrix: usa el `.deb` del release oficial o `./scripts/setup-linux.sh --install-motrix`.

### Fedora

```bash
sudo dnf install python3 mkvtoolnix mpv

git clone https://github.com/Juan-qwerty/rebuild-of-naruto-toolkit.git
cd rebuild-of-naruto-toolkit
./scripts/setup-linux.sh
```

En Fedora se recomienda **mpv** porque VLC está en RPM Fusion, no en los repositorios base. Si
quieres VLC, habilita RPM Fusion primero. Motrix: `.rpm` del release oficial o
`./scripts/setup-linux.sh --install-motrix`.

### macOS

```bash
brew install python mkvtoolnix
brew install --cask vlc
# Alternativa: brew install mpv

git clone https://github.com/Juan-qwerty/rebuild-of-naruto-toolkit.git
cd rebuild-of-naruto-toolkit
./scripts/setup-macos.sh
```

Motrix: `brew install --cask motrix` (requiere macOS 13+) o el `.dmg` oficial (`arm64` para Apple
Silicon, `x64` para Intel). El script también acepta `--install` y `--install-motrix`.

### Cualquier sistema

```bash
python3 rebuild.py doctor
python3 rebuild.py init
```

`doctor` muestra qué falta y el comando de instalación de tu sistema. **No falla** si falta una
dependencia opcional: solo te dice qué instalar. `init` crea `Inbox/`, `Corruptos/`, `Duplicados/`,
las carpetas `Season XX/` y el estado inicial.

## Descargar con Motrix y Sync

El flujo detallado está en [`docs/MOTRIX.md`](docs/MOTRIX.md). En resumen:

1. Instala Motrix y ábrelo una vez.
2. En **Ajustes → Descargas**, pon como carpeta `Inbox/` del repo y 16 conexiones por servidor.
3. Abre el enlace de Sync en el navegador.
4. Usa la extensión de Motrix (recomendado) o captura la URL firmada del archivo desde
   **F12 → Network** al pulsar Download.
5. Si la añades a mano, usa el **mismo User-Agent** del navegador que generó la URL.

Con el toolkit:

```bash
python3 rebuild.py motrix-add "https://m109.syncusercontent1.com/..." \
  --name "Naruto 5a - Entrance Exam [4.3] (1080p).mkv" \
  --user-agent "Mozilla/5.0 ..."
```

`motrix-add` avisa si el enlace es de Sync y no pasas `--user-agent`. La URL firmada caduca y no
debe compartirse. Si Motrix usa otra ruta de configuración, indícala con `--settings` o con la
variable `MOTRIX_SETTINGS`.

## Organizar

Deja los MKV completos en `Inbox/` (o en `Nuevos capitulos/` si vienes del proyecto antiguo) y
ejecuta:

```bash
python3 rebuild.py organize --dry-run   # simula, no mueve nada
python3 rebuild.py organize             # mueve, copia subtítulos y actualiza estado
```

El organizador:

- Detecta el episodio por set/parte, `SxxEyy`, `1x02` o título.
- **No toca** un archivo mientras exista su `.aria2`, `.crdownload`, `.part` o `.partial`, ni
  mientras Motrix lo tenga como descarga activa (consulta su RPC local si Motrix está abierto).
- Comprueba tamaño (Set 1, Set 3 y Set 4) y estructura Matroska; si está dañado, lo mueve a `Corruptos/`.
- Si ya existe el episodio, manda el nuevo archivo a `Duplicados/` (o avisa si el tamaño no coincide).
- Copia el subtítulo maestro y marca el audio japonés como predeterminado.
- Regenera `ORDEN DE CAPITULOS.txt`, los dos CSV y `Ver en orden.m3u`.

Si falta `mkvmerge`, no hay espacio temporal o se agota el tiempo, el archivo se queda en `Inbox`
como **No verificado** y `organize` termina con código distinto de 0; no se mueve a `Corruptos`.
Usa `--no-structure` solo si aceptas explícitamente omitir esa comprobación.

Opciones útiles:

```bash
python3 rebuild.py organize --no-structure   # no remuxea (más rápido, menos seguro)
python3 rebuild.py organize --no-size        # no compara tamaños
python3 rebuild.py organize --inbox /ruta/a/descargas
```

## Verificar

```bash
python3 rebuild.py verify
python3 rebuild.py verify --no-structure   # rápido
python3 rebuild.py verify --quarantine     # mueve dañados a Corruptos y duplicados a Duplicados
```

La verificación comprueba tamaño, estructura Matroska, subtítulo `.spa.srt`, archivos no
identificados y duplicados. Al terminar reescribe el estado para que los CSV, `ORDEN` y la lista
M3U reflejen solo lo que existe. También avisa si hay videos completos pendientes en `Inbox`; no los
mezcla con la biblioteca. Si falta `mkvmerge`, no hay espacio temporal o se agota el tiempo, los MKV
aparecen como **No verificado** (ni OK ni corruptos) y `verify` devuelve un código distinto de 0.
`--no-structure` muestra **Omitida** y es una decisión explícita, no un error.

## Reproducir

```bash
python3 rebuild.py play
python3 rebuild.py play --dry-run
python3 rebuild.py --player "/ruta/a/mpv" play
```

Abre VLC (o mpv) con japonés + español y **en el orden de los episodios**, no en orden alfabético.
También puedes abrir `Ver en orden.m3u` con VLC, mpv, Jellyfin, Plex o Kodi.

## Estructura

```text
rebuild-of-naruto-toolkit/
├─ rebuild.py              # CLI principal (solo biblioteca estándar)
├─ data/
│  ├─ episodes.csv         # 74 episodios
│  └─ set1_sources.csv     # 17 archivos del Set 1
├─ subtitles/
│  └─ Season 01/ ... Season 08/   # 74 SRT en español
├─ docs/                   # guías por sistema y Motrix
├─ scripts/                # setup para Windows/Linux/macOS
├─ tests/                  # pruebas sin videos reales
├─ Inbox/                  # deja aquí los MKV nuevos
├─ Corruptos/              # archivos dañados
├─ Duplicados/             # duplicados
└─ Season 01/ ... Season 08/   # biblioteca (ignorada por git)
```

La biblioteca por defecto es la raíz del repo. Para usar otra carpeta:

```bash
python3 rebuild.py --library "/ruta/a/Rebuild of Naruto" organize
```

Si la biblioteca es la carpeta antigua `Rebuild of Naruto/` y el inbox está en
`Nuevos capitulos/` al mismo nivel, el toolkit lo detecta. También puedes forzarlo con `--inbox`.

## Comandos

Las opciones globales (`--library`, `--player`, `--mkvmerge`, `--mkvpropedit`) van **antes** del
subcomando. `--inbox` va **después** de `organize`.

| Comando | Función |
|---|---|
| `doctor` | Comprueba Python, datos, subtítulos, MKVToolNix, reproductor y Motrix |
| `init` | Crea la estructura de biblioteca y el estado inicial |
| `organize` | Mueve y verifica MKV nuevos |
| `verify` | Verifica la biblioteca y regenera el estado |
| `play` | Reproduce los episodios en orden con VLC/mpv |
| `motrix-add` | Añade una URL directa a Motrix por RPC |

## Motrix, Sync y Real-Debrid

- Motrix acelera las descargas con 16 conexiones y reanuda mejor que un navegador.
- La extensión oficial actual es `motrixapp/motrix-extension` (Motrix 2.5.x, MDXP/16801).
- `motrix-add` usa el RPC raw de aria2 en 16800, no MDXP.
- La extensión de Motrix es la forma más cómoda de capturar enlaces de Sync con sus cabeceras.
- Si capturas la URL a mano, incluye `datakey`, `signature` y el User-Agent del navegador.
- **Real-Debrid no soporta Sync.com**: no es un error de configuración.
- El AppImage de Motrix sirve para descargar, pero no registra la integración local con el
  navegador; usa el paquete `.pacman`/`.deb`/`.rpm` o el método manual.

Más detalles: [`docs/MOTRIX.md`](docs/MOTRIX.md).

## Solución de problemas

- **No detecta un capítulo:** incluye `S01E02` en el nombre o revisa el título.
- **Tamaño bajo:** el archivo está incompleto o es de otra calidad; vuelve a descargarlo.
- **Estructura dañada:** el MKV está corrupto; el organizador lo manda a `Corruptos/`.
- **Se queda en `Inbox` con un `.aria2` o como descarga activa en Motrix:** todavía se está
  descargando; espera a que termine. Motrix 2.5.x puede usar SQLite y no crear `.aria2`; mientras
  Motrix esté abierto, `organize` consulta su RPC y no mueve descargas activas.
- **Motrix no responde:** ábrelo antes de `motrix-add` y comprueba el puerto RPC (16800).
- **VLC reproduce en inglés:** usa `python3 rebuild.py play` o configura el audio `jpn`.
- **No aparecen los subtítulos:** el `.spa.srt` debe estar junto al MKV y con el mismo nombre base.
- **Windows Defender va lento:** excluye solo la carpeta de la biblioteca si es necesario.
- **macOS bloquea VLC/Motrix:** ábrelos una vez desde Finder y permite la ejecución.

Más detalles en [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md).

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Las pruebas no necesitan videos reales. Si tienes MKVToolNix portable en Windows:

```powershell
$env:MKVMERGE = "C:\ruta\a\MKVToolNix\mkvmerge.exe"
$env:MKVPROPEDIT = "C:\ruta\a\MKVToolNix\mkvpropedit.exe"
python -m unittest discover -s tests -v
```

GitHub Actions ejecuta la suite en Ubuntu, Windows y macOS con Python 3.10 y 3.12, y valida la
sintaxis de los scripts.

## English quick start

This is a cross-platform Python 3 toolkit for the *Rebuild of Naruto* fan edit. It contains no
videos, only the Spanish subtitles and episode metadata.

```bash
python3 rebuild.py doctor
python3 rebuild.py init
# put complete MKVs in Inbox/
python3 rebuild.py organize --dry-run
python3 rebuild.py organize
python3 rebuild.py verify
python3 rebuild.py play
```

See [`docs/MOTRIX.md`](docs/MOTRIX.md) for downloading from Sync with Motrix. Windows users can
run `scripts\setup-windows.bat`; Linux/macOS users can run `scripts/setup-linux.sh` or
`scripts/setup-macos.sh`.

## Créditos y licencia

- Código: licencia MIT (ver `LICENSE`).
- Subtítulos: **dvkkha** y **Maediem**; se incluyen con crédito y autorización (ver `NOTICE.md`).
- Motrix, MKVToolNix, VLC y mpv pertenecen a sus autores.

No se incluyen videos ni binarios de terceros. Consigue los MKV por tu cuenta y respeta la
legislación de tu país.
