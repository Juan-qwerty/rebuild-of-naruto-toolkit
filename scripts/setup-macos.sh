#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL=0
INSTALL_MOTRIX=0

usage() {
  cat <<'EOF'
Uso: scripts/setup-macos.sh [opciones]

  --install          Instala Python, MKVToolNix y VLC con Homebrew.
  --install-motrix   Instala Motrix con Homebrew Cask.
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

echo "=== Rebuild of Naruto Toolkit - macOS setup ==="
echo "Repo: $ROOT"

if ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew no esta instalado: https://brew.sh/"
  echo "Instala las dependencias con:"
  echo "  brew install python mkvtoolnix && brew install --cask vlc"
  if [ "$INSTALL" -eq 1 ] || [ "$INSTALL_MOTRIX" -eq 1 ]; then
    exit 1
  fi
else
  if [ "$INSTALL" -eq 1 ]; then
    brew install python mkvtoolnix
    brew install --cask vlc
  fi
  if [ "$INSTALL_MOTRIX" -eq 1 ]; then
    brew install --cask motrix
    echo "Abre Motrix una vez para crear su configuracion."
  fi
fi

echo ""
echo "Motrix: tambien puedes descargar el DMG oficial (arm64 para Apple Silicon,"
echo "x64 para Intel) desde https://github.com/agalwood/Motrix/releases"
echo ""

PYTHON="$(command -v python3 || command -v python || true)"
if [ -z "$PYTHON" ]; then
  echo "Falta python3. Instalalo y vuelve a ejecutar este script." >&2
  exit 1
fi

"$PYTHON" "$ROOT/rebuild.py" doctor
echo ""
echo "Siguiente paso: python3 rebuild.py init"
