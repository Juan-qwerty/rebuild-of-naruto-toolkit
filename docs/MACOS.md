# macOS

## Instalar dependencias

Con Homebrew:

```bash
brew install python mkvtoolnix
brew install --cask vlc
# Alternativa: brew install mpv
```

Motrix:

```bash
brew install --cask motrix
```

El cask de Motrix requiere **macOS 13 o superior**. Si tienes una versión anterior, usa el `.dmg`
oficial que corresponda a tu sistema o actualiza macOS. También puedes descargar el `.dmg` oficial de
https://github.com/agalwood/Motrix/releases (`arm64` para Apple Silicon, `x64` para Intel) y
arrastrarlo a Aplicaciones.

Script de preparación:

```bash
./scripts/setup-macos.sh              # solo comprueba
./scripts/setup-macos.sh --install    # Python, MKVToolNix y VLC
./scripts/setup-macos.sh --install-motrix
```

## Clonar y preparar

```bash
git clone https://github.com/Juan-qwerty/rebuild-of-naruto-toolkit.git
cd rebuild-of-naruto-toolkit
python3 rebuild.py doctor
python3 rebuild.py init
```

`doctor` busca VLC en `/Applications/VLC.app/Contents/MacOS/VLC` y mpv en Homebrew. Si no los
encuentra, muestra el comando de instalación; no falla por ello.

## Descargar y organizar

1. Configura Motrix para guardar en `Inbox/`.
2. Descarga los MKV (ver [`MOTRIX.md`](MOTRIX.md)).
3. Ejecuta:

```bash
python3 rebuild.py organize --dry-run
python3 rebuild.py organize
python3 rebuild.py verify
```

## Reproducir

```bash
python3 rebuild.py play
```

El script busca VLC y mpv en las rutas habituales de macOS. Si macOS bloquea la app, ábrela una vez
desde Finder y permite la ejecución en **Ajustes del Sistema → Privacidad y seguridad**.

## Notas

- En Apple Silicon, usa el DMG `arm64` de Motrix y VLC universal.
- Si la integración del navegador de Motrix falla, captura la URL de Sync manualmente
  ([`MOTRIX.md`](MOTRIX.md)).
- Los discos externos con formato exFAT funcionan; el organizador usa `pathlib` y no depende de
  mayúsculas/minúsculas.
- La verificación de estructura necesita espacio temporal para el remux de comprobación.
- Si Gatekeeper pone en cuarentena un script descargado, ejecuta
  `xattr -d com.apple.quarantine scripts/setup-macos.sh` solo si confías en el archivo.
