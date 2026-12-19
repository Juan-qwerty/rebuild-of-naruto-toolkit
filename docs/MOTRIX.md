# Motrix: descargas rápidas y Sync

Motrix es el gestor recomendado para bajar los MKV. Usa varias conexiones y reanuda mejor que un
navegador cuando la WiFi se corta. El toolkit **no descarga videos**: solo prepara la tarea para
Motrix o verifica lo que ya bajaste.

## Instalar Motrix

Descarga siempre el release más reciente:
https://github.com/agalwood/Motrix/releases

En Motrix 2.5.2 los nombres reales son, por ejemplo: `Motrix-2.5.2-x64.pacman`,
`Motrix_2.5.2_amd64.deb`, `Motrix-2.5.2.x86_64.rpm`, `Motrix-Setup-2.5.2.exe` y
`Motrix-2.5.2-x64.dmg` (con variantes `arm64`). Los scripts usan el release más reciente, no una
versión fija.

### Windows

- Asset: `Motrix-Setup-*.exe`.
- Ejecuta el instalador y abre Motrix una vez.
- Los instaladores de Motrix no están firmados; Windows SmartScreen puede pedir confirmación.
  Descarga siempre desde el release oficial.
- Opción automática:

```powershell
.\scripts\setup-windows.ps1 -InstallMotrix
```

El script consulta la API de GitHub, descarga el instalador oficial y lo ejecuta en modo silencioso.
También puedes instalarlo a mano desde el release.

### CachyOS / Arch Linux

El release oficial incluye un paquete `.pacman`:

```bash
# Opción manual: descarga el asset .pacman más reciente desde el release
sudo pacman -U Motrix-*-x64.pacman
```

Opción automática (descarga el `.pacman` oficial y lo instala con `pacman -U`):

```bash
./scripts/setup-linux.sh --install-motrix
```

### Debian / Ubuntu

```bash
sudo apt install ./Motrix*amd64.deb
```

O `./scripts/setup-linux.sh --install-motrix`, que descarga el `.deb` oficial.

### Fedora

```bash
sudo dnf install ./Motrix*.x86_64.rpm
```

O `./scripts/setup-linux.sh --install-motrix`, que descarga el `.rpm` oficial.

### macOS

```bash
brew install --cask motrix
```

El cask de Motrix requiere **macOS 13 o superior**; si usas una versión anterior, descarga el `.dmg`
oficial. También puedes usar el `.dmg` (`arm64` para Apple Silicon, `x64` para Intel) y arrastrar
Motrix a Aplicaciones. El script `./scripts/setup-macos.sh --install-motrix` usa Homebrew Cask.

### AppImage (Linux)

El AppImage funciona para descargar, pero **no registra el host de mensajería nativa** del
navegador. Si lo usas, tendrás que añadir las URLs a mano con `motrix-add` o con **Nueva tarea**.
Para la integración con el navegador, usa el paquete `.pacman`/`.deb`/`.rpm`.

## Configurar Motrix

1. Abre **Ajustes → Descargas**.
2. Carpeta predeterminada: la carpeta `Inbox` del repo (por ejemplo
   `~/rebuild-of-naruto-toolkit/Inbox` en Linux/macOS, o `%USERPROFILE%\rebuild-of-naruto-toolkit\Inbox`
   en Windows).
3. Conexiones por servidor: **16** (o 8 si el servidor se queja).
4. Descargas simultáneas: **1** o **2** para no saturar la WiFi.
5. En **Ajustes → Integración → Extensiones del navegador**, deja activado el puente.

Motrix guarda su configuración en:

| Sistema | Ruta habitual |
|---|---|
| Windows | `%APPDATA%\Motrix\settings.json` |
| Linux | `~/.config/Motrix/settings.json` (o `$XDG_CONFIG_HOME/Motrix/settings.json`) |
| macOS | `~/Library/Application Support/Motrix/settings.json` |

Si usas una ruta distinta, pásala con `--settings` o define `MOTRIX_SETTINGS`. El toolkit lee
`engine.rpcPort` y `engine.rpcSecret`; no muestra el secreto.

## Extensión del navegador

Para Motrix 2.5.x, la extensión oficial actual es
[`motrixapp/motrix-extension`](https://github.com/motrixapp/motrix-extension). Es la extensión
oficial para Motrix 2.5.x y usa el protocolo MDXP/MBP1; no uses builds antiguos de terceros.

- Chrome: https://chromewebstore.google.com/detail/motrix-extension/lggbokfckofcgjndaboioakcmincinpo
- Microsoft Edge: https://microsoftedge.microsoft.com/addons/detail/motrix-extension/efcflljngohddnmfmebiamigoikmdfbf
- Firefox: https://addons.mozilla.org/en-US/firefox/addon/motrix-extension/
- Guía oficial: https://motrix.app/manual/browser-extension/

La extensión requiere Chrome 120+, Edge actual o Firefox 142+, y una versión compatible de Motrix.
Después:

1. Abre la extensión y pulsa **Pair**.
2. Motrix mostrará un código de 8 caracteres.
3. Confirma que tú iniciaste la petición e introduce el código.

Si usas el AppImage en Linux, la integración local puede no funcionar; usa el paquete nativo o el
método manual. Safari usa una app aparte publicada por Motrix y requiere macOS 13+.

## Descargar de Sync

Sync no ofrece un enlace HTTP permanente en la página: la web genera una URL firmada
(`https://m109.syncusercontent1.com/...`) al pulsar Download. Hay dos formas de llevarla a Motrix.

### Opción A: extensión (recomendada)

1. Abre el enlace de Sync en el navegador.
2. Entra en la carpeta compartida y pulsa **Download** en el archivo.
3. Si la extensión está emparejada, Motrix recibe la descarga y la guarda en `Inbox`.

Si la extensión no captura Sync, usa la opción B.

### Opción B: capturar la URL manualmente

1. Abre el enlace de Sync y entra en el archivo concreto (no uses la URL de la carpeta).
2. Abre las herramientas de desarrollador (F12) → **Network**.
3. Pulsa **Download** en el archivo.
4. Busca la petición a `syncusercontent1.com` y copia la URL completa (incluye `datakey`,
   `signature`, etc.). También puedes usar **Copy → Copy as cURL** y extraer la URL.
5. Copia el User-Agent del navegador con `navigator.userAgent` en la consola.
6. Añádela con el toolkit:

```bash
python3 rebuild.py motrix-add "https://m109.syncusercontent1.com/..." \
  --name "Naruto 5a - Entrance Exam [4.3] (1080p).mkv" \
  --user-agent "Mozilla/5.0 ..."
```

`motrix-add` valida que la URL sea HTTP/HTTPS y **avisa** si es de Sync y no pasas `--user-agent`.
También admite `--referer`, `--dir`, `--port`, `--secret` y `--dry-run`.

Si prefieres hacerlo en Motrix: **Nueva tarea**, pega la URL, elige la carpeta `Inbox`, pon 16
conexiones y un User-Agent personalizado.

> La URL firmada puede caducar o estar ligada al User-Agent/IP. No la compartas. Si falla con 403,
> vuelve a capturarla desde el navegador.

## Verificar la descarga

Mientras Motrix descarga, **no muevas el MKV**. El organizador ignora automáticamente cualquier
video con `.aria2`, `.crdownload`, `.part` o `.partial`. Además, si Motrix está abierto, consulta su
RPC local (`aria2.tellActive`) y no toca los archivos que Motrix tenga como descarga activa.

Motrix 2.5.x puede guardar el progreso en SQLite (`aria2.db`) y no crear el `.aria2` clásico; por eso
la comprobación por RPC es importante cuando usas `motrix-add` o la extensión. Si Motrix está
cerrado, espera a que la descarga haya terminado en la UI antes de organizar.

```bash
python3 rebuild.py organize --dry-run
python3 rebuild.py organize
python3 rebuild.py verify
```

El organizador comprueba tamaño y estructura. Si el archivo está incompleto o dañado, va a
`Corruptos/` y no entra en la biblioteca.

## RPC de Motrix: 16800 frente a MDXP/16801

Hay dos interfaces distintas:

- **RPC raw de aria2, puerto 16800** (`http://127.0.0.1:<rpcPort>/jsonrpc`): es lo que usa
  `motrix-add` con `aria2.addUri` y el token de `engine.rpcSecret`.
- **MDXP/MBP1, puerto 16801**: es el protocolo de la extensión/CLI de Motrix 2. La extensión y las
  herramientas de Motrix 2 lo usan para emparejar y enviar tareas; no es el RPC raw de aria2.

El puerto 16800 puede no aparecer en la UI de Motrix si una versión cambia la integración. Si
`motrix-add` no conecta, prueba con Motrix abierto y comprueba el puerto real en `settings.json`;
si sigue sin funcionar, usa la extensión oficial o crea la tarea a mano en **Nueva tarea**. No
hace falta abrir ningún puerto al exterior: todo es local.

Si `motrix-add` dice que no puede conectar:

- Abre Motrix antes de ejecutar el comando.
- Comprueba que el puerto de `settings.json` coincide.
- Cierra y vuelve a abrir Motrix si cambiaste la configuración.
- Usa `--dry-run` para comprobar la ruta y el payload (con el token redactado) sin enviar nada.

## Real-Debrid

Real-Debrid **no soporta Sync.com**. Su lista de hosters no incluye `sync.com` y el enlace de Sync es
una vista de carpeta, no un archivo directo. No es un error de configuración.
