#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL=0
INSTALL_MOTRIX=0

usage() {
  cat <<'EOF'
Uso: scripts/setup-linux.sh [opciones]

  --install          Instala Python 3, MKVToolNix y VLC/mpv con el gestor del sistema.
  --install-motrix   Descarga e instala el paquete oficial de Motrix (.pacman/.deb/.rpm).
  -h, --help         Muestra esta ayuda.

Sin opciones solo comprueba dependencias; no instala nada.
EOF
}

for arg in "$@"; do
  case "$arg" in
    --install) INSTALL=1 ;;
    --install-motrix) INSTALL_MOTRIX=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Opcion desconocida: $arg" >&2; usage >&2; exit 2 ;;
  esac
done

echo "=== Rebuild of Naruto Toolkit - Linux setup ==="
echo "Repo: $ROOT"

if command -v pacman >/dev/null 2>&1; then
  PKG=pacman
  echo "Detectado Arch/CachyOS (pacman)."
  echo "Dependencias: sudo pacman -S --needed python mkvtoolnix-cli vlc"
elif command -v apt-get >/dev/null 2>&1; then
  PKG=apt
  echo "Detectado Debian/Ubuntu (apt)."
  echo "Dependencias: sudo apt update && sudo apt install python3 mkvtoolnix vlc"
elif command -v dnf >/dev/null 2>&1; then
  PKG=dnf
  echo "Detectado Fedora (dnf)."
  echo "Dependencias: sudo dnf install python3 mkvtoolnix mpv"
  echo "Nota: VLC en Fedora requiere RPM Fusion; mpv esta en los repositorios base."
else
  PKG=unknown
  echo "No reconozco el gestor de paquetes. Instala Python 3, MKVToolNix y VLC/mpv manualmente."
fi

run_root() {
  if [ "$(id -u)" -eq 0 ]; then
    "$@"
  elif command -v sudo >/dev/null 2>&1; then
    sudo "$@"
  else
    echo "Necesitas privilegios de root o sudo para instalar paquetes." >&2
    return 1
  fi
}

if [ "$INSTALL" -eq 1 ]; then
  case "$PKG" in
    pacman)
      run_root pacman -S --needed --noconfirm python mkvtoolnix-cli vlc
      ;;
    apt)
      run_root apt-get update
      run_root apt-get install -y python3 mkvtoolnix vlc
      ;;
    dnf)
      run_root dnf install -y python3 mkvtoolnix mpv
      ;;
    *)
      echo "Instala las dependencias manualmente y vuelve a ejecutar el script." >&2
      ;;
  esac
fi

install_motrix() {
  if ! command -v python3 >/dev/null 2>&1; then
    echo "Falta python3; no puedo consultar el release de Motrix." >&2
    return 1
  fi
  if ! command -v curl >/dev/null 2>&1; then
    echo "Falta curl; descarga el paquete manualmente desde el release oficial." >&2
    return 1
  fi

  case "$PKG" in
    pacman) asset_re='\.pacman$' ;;
    apt) asset_re='\.deb$' ;;
    dnf) asset_re='\.rpm$' ;;
    *) echo "Gestor no reconocido; descarga Motrix manualmente." >&2; return 1 ;;
  esac

  case "$(uname -m)" in
    x86_64|amd64) arch_re='(x64|amd64|x86_64)' ;;
    aarch64|arm64) arch_re='(arm64|aarch64)' ;;
    *) echo "Arquitectura no soportada por este instalador automatico." >&2; return 1 ;;
  esac

  echo "Consultando el ultimo release oficial de Motrix..."
  release_json="$(curl -fsSL \
    -H 'User-Agent: Rebuild-of-Naruto-Toolkit' \
    https://api.github.com/repos/agalwood/Motrix/releases/latest)" || {
    echo "No pude consultar GitHub. Descarga Motrix manualmente." >&2
    return 1
  }

  url="$(printf '%s' "$release_json" | python3 -c '
import json
import re
import sys

try:
    data = json.load(sys.stdin)
except json.JSONDecodeError:
    sys.exit(0)

name_re = re.compile(sys.argv[1], re.IGNORECASE)
arch_re = re.compile(sys.argv[2], re.IGNORECASE)
for asset in data.get("assets", []):
    name = asset.get("name", "")
    if name_re.search(name) and arch_re.search(name):
        print(asset.get("browser_download_url", ""))
        break
' "$asset_re" "$arch_re")"

  if [ -z "$url" ]; then
    echo "No encontre un paquete compatible en el release." >&2
    echo "Descarga Motrix manualmente: https://github.com/agalwood/Motrix/releases" >&2
    return 1
  fi

  case "$url" in
    https://github.com/agalwood/Motrix/releases/download/*) ;;
    *) echo "La URL del paquete no es oficial; cancelando." >&2; return 1 ;;
  esac

  filename="$(basename "$url")"
  tmpdir="$(mktemp -d)"
  package="$tmpdir/$filename"
  echo "Descargando $filename ..."
  if ! curl -fL --proto '=https' --tlsv1.2 -o "$package" "$url"; then
    echo "La descarga fallo." >&2
    rm -rf "$tmpdir"
    return 1
  fi

  status=0
  case "$PKG" in
    pacman) run_root pacman -U --noconfirm "$package" || status=$? ;;
    apt) run_root apt-get install -y "$package" || status=$? ;;
    dnf) run_root dnf install -y "$package" || status=$? ;;
  esac
  rm -rf "$tmpdir"
  if [ "$status" -eq 0 ]; then
    echo "Motrix instalado. Abrelo una vez para crear su configuracion."
  else
    echo "La instalacion de Motrix fallo; puedes instalarlo desde el paquete del release." >&2
  fi
  return "$status"
}

echo ""
if [ "$INSTALL_MOTRIX" -eq 1 ]; then
  install_motrix || true
else
  echo "Motrix (recomendado): ejecuta este script con --install-motrix"
  echo "o descarga el paquete .pacman/.deb/.rpm del release oficial:"
  echo "  https://github.com/agalwood/Motrix/releases"
  case "$PKG" in
    pacman) echo "  sudo pacman -U Motrix-*-x64.pacman" ;;
    apt) echo "  sudo apt install ./Motrix*amd64.deb" ;;
    dnf) echo "  sudo dnf install ./Motrix*.x86_64.rpm" ;;
  esac
  echo "El AppImage sirve para descargar, pero la integracion local con el navegador"
  echo "puede no funcionar; en ese caso usa el metodo manual de docs/MOTRIX.md."
fi

PYTHON="$(command -v python3 || command -v python || true)"
if [ -z "$PYTHON" ]; then
  echo "Falta python3. Instalalo y vuelve a ejecutar este script." >&2
  exit 1
fi

echo ""
"$PYTHON" "$ROOT/rebuild.py" doctor
echo ""
echo "Siguiente paso: python3 rebuild.py init"
