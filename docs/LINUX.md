# Linux (CachyOS / Arch, Debian, Fedora)

El toolkit es Python puro; funciona en cualquier distribución con Python 3.10+.

## Instalar dependencias

### CachyOS / Arch Linux

```bash
sudo pacman -S --needed python mkvtoolnix-cli vlc
# Alternativa a VLC: sudo pacman -S mpv
```

`mkvtoolnix-cli` incluye `mkvmerge` y `mkvpropedit`; no hace falta la GUI.

### Debian / Ubuntu

```bash
sudo apt update
sudo apt install python3 mkvtoolnix vlc
# Alternativa a VLC: sudo apt install mpv
```

### Fedora

```bash
sudo dnf install python3 mkvtoolnix mpv
```

En Fedora se recomienda **mpv** porque VLC está en RPM Fusion. Si quieres VLC:

```bash
sudo dnf install \
  https://download1.rpmfusion.org/free/fedora/rpmfusion-free-release-$(rpm -E %fedora).noarch.rpm
sudo dnf install vlc
```

## Script de preparación

```bash
./scripts/setup-linux.sh              # solo comprueba
./scripts/setup-linux.sh --install    # instala Python, MKVToolNix y VLC/mpv
./scripts/setup-linux.sh --install-motrix
```

`--install` usa `pacman`, `apt-get` o `dnf` según el sistema. `--install-motrix` descarga el
paquete oficial del release de Motrix (`.pacman`, `.deb` o `.rpm` según tu gestor), comprueba que la
URL sea de GitHub y lo instala. No ejecutes esos flags si no quieres instalar paquetes.

## Motrix en Linux

El release oficial incluye paquetes nativos:

- CachyOS/Arch: `.pacman` → `sudo pacman -U Motrix-*-x64.pacman`
- Debian/Ubuntu: `.deb` → `sudo apt install ./Motrix*amd64.deb`
- Fedora: `.rpm` → `sudo dnf install ./Motrix*.x86_64.rpm`

El **AppImage** sirve para descargar, pero no registra la integración local con el navegador. Para
usar la extensión de Motrix, instala el paquete nativo. Si usas AppImage, añade las URLs con
`motrix-add` o con **Nueva tarea**.

Más detalles en [`MOTRIX.md`](MOTRIX.md).

## Clonar y preparar

```bash
git clone https://github.com/Juan-qwerty/rebuild-of-naruto-toolkit.git
cd rebuild-of-naruto-toolkit
python3 rebuild.py doctor
python3 rebuild.py init
```

`doctor` te dirá si falta `mkvmerge`, `mkvpropedit`, VLC/mpv o Motrix, con el comando de tu
distribución. No falla si falta algo: solo muestra sugerencias.

## Descargar y organizar

1. Configura Motrix para guardar en `Inbox/`.
2. Descarga los MKV (ver [`MOTRIX.md`](MOTRIX.md)). Mientras exista un `.aria2` al lado o Motrix
   los tenga como descarga activa, el organizador no toca el archivo.
3. Ejecuta:

```bash
python3 rebuild.py organize --dry-run
python3 rebuild.py organize
python3 rebuild.py verify
```

Si vienes del proyecto antiguo y la biblioteca está en `Rebuild of Naruto/` con el inbox en
`Nuevos capitulos/`, el toolkit detecta el inbox hermano. También puedes usar:

```bash
python3 rebuild.py --library "/ruta/a/Rebuild of Naruto" organize \
  --inbox "/ruta/a/Nuevos capitulos"
```

## Reproducir

```bash
python3 rebuild.py play
```

VLC/mpv se abren con audio japonés y subtítulos españoles, en orden de episodio. Si usas Wayland y
tienes problemas de ventana, prueba `mpv` o
`python3 rebuild.py --player /usr/bin/mpv play`.

## Notas

- Los archivos grandes deben estar en un disco con espacio suficiente; la verificación de
  estructura usa un temporal del mismo tamaño.
- Si `mkvpropedit` falla por permisos, comprueba que el usuario sea dueño de la carpeta de la
  biblioteca.
- En CachyOS, `mkvtoolnix-cli` es suficiente; no hace falta la GUI.
- Para discos exFAT/NTFS, evita reproducir mientras organizas para no bloquear el archivo.
