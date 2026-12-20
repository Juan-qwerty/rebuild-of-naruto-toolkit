# Desarrollo

## Estructura

- `rebuild.py`: CLI y lógica principal.
- `data/episodes.csv`: 74 episodios (`;`, UTF-8 con BOM).
- `data/set1_sources.csv`: 17 archivos del Set 1 con tamaño esperado.
- `subtitles/Season XX/`: 74 subtítulos maestros en español.
- `tests/`: pruebas con `unittest`, sin videos reales.
- `docs/`: guías por sistema y Motrix.

## Formato de datos

`data/episodes.csv`:

```text
season;episode;code;title;source_part;expected_gb;subtitle
1;1;S01E01;Academy Days;1a;8.0;subtitles/Season 01/Rebuild of Naruto - S01E01 - Academy Days.spa.srt
```

`data/set1_sources.csv`:

```text
part;code;title;expected_gb;source_name
1a;S01E01;Academy Days;8.0;Naruto 1a - Academy Days [4.3] (1080p).mkv
```

- `source_part` se usa para el Set 1 (arcos `1a`–`7d`).
- `expected_gb` se usa para el Set 1, el Set 3 (Kakashi Gaiden: 8.7, 12.2 y 5.5 GB) y el Set 4
  (Naruto Shippuden: 23 episodios, 4.2–19.1 GB).
- `source_name` fija el nombre exacto del Set 1 en la biblioteca.
- El “Arco” del `Mapa de origen - Set 1.csv` se deriva del primer dígito de `source_part`.
- El Set 3 se reconoce por `Kakashi Gaiden 1a`→`S03E01`, `2a`→`S03E02`, `3a`→`S03E03`
  (`KAKASHI_PARTS` en `rebuild.py`).
- El Set 4 se reconoce por `Naruto Shippuden 1a`→`S04E01` … `9c`→`S04E23` (`SET4_PARTS` en
  `rebuild.py`). Los alias `The First Exam`/`The Second Exam`→`Test` están en `TITLE_ALIASES`.
- Para el resto de temporadas, el organizador usa `SxxEyy`/título y el nombre
  `Rebuild of Naruto - SxxEyy - Título.mkv`.
- Los subtítulos se referencian con ruta relativa al repo.

## Estado generado

`write_state()` genera:

- `Mapa de episodios.csv`
- `Mapa de origen - Set 1.csv`
- `ORDEN DE CAPITULOS.txt`
- `Ver en orden.m3u`

El estado se calcula con `library_video_map()`: se escanean los MKV de `Season XX/`, se emparejan
con `match_episode()` y se prefiere el nombre canónico. Así los CSV, el ORDEN y la lista M3U no se
quedan obsoletos si un archivo se renombra o se borra. Estos archivos están en `.gitignore`: no se
suben al repo.

Las descargas parciales (`.aria2`, `.crdownload`, `.part`, `.partial`) se excluyen del organizador,
de `verify` y del estado. Además, `organize` consulta el RPC local de Motrix (`aria2.tellActive`) si
está disponible y tampoco mueve descargas activas: Motrix 2.5.x puede usar SQLite en vez de crear un
`.aria2` junto al MKV.

## Añadir/corregir episodios

1. Copia el SRT a `subtitles/Season XX/` con el nombre
   `Rebuild of Naruto - SxxEyy - Título.spa.srt`.
2. Añade la fila en `data/episodes.csv`.
3. Si es Set 1, añade también `data/set1_sources.csv` con el nombre exacto y el tamaño de la página.
   Si es Set 3 o Set 4, añade su tamaño esperado en `episodes.csv` y su mapeo (`KAKASHI_PARTS` o
   `SET4_PARTS`); si el nombre de origen usa un título distinto, añade el alias en `TITLE_ALIASES`.
4. Ejecuta los tests y `verify`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Los tests no necesitan videos reales. Las pruebas de estructura se omiten si `mkvmerge` no está
disponible. Si usas una copia portable, cópiala a `tools/MKVToolNix/` o `Herramientas/MKVToolNix/`
(ignoradas por git) o define `MKVMERGE`/`MKVPROPEDIT`. En Windows:

```powershell
$env:MKVMERGE = "C:\ruta\a\MKVToolNix\mkvmerge.exe"
$env:MKVPROPEDIT = "C:\ruta\a\MKVToolNix\mkvpropedit.exe"
python -m unittest discover -s tests -v
```

La suite incluye comprobaciones de:

- 74 episodios y 74 subtítulos.
- Detección de nombres Set 1, Set 3 (`Kakashi Gaiden`), Set 4 (`Naruto Shippuden`), `SxxEyy`,
  `1x02` y títulos.
- Descargas parciales y descargas activas de Motrix ignoradas.
- Estado coherente (CSV/ORDEN/M3U) y orden de reproducción.
- Payload RPC de Motrix y aviso de User-Agent para Sync.
- `doctor` sin dependencias opcionales.
- Higiene del repo: sin videos, binarios, rutas personales, tokens ni claves.

## CI

`.github/workflows/tests.yml` ejecuta la suite en Ubuntu, Windows y macOS con Python 3.10 y 3.12,
instala MKVToolNix y valida la sintaxis de los scripts de shell y PowerShell. No se suben videos,
binarios de Motrix/MKVToolNix ni logs.

## Reglas del repo

- **No** subir MKV/MP4 ni archivos de más de 2 MB.
- **No** subir rutas absolutas de usuario, SSID, tokens de Sync, secretos RPC ni logs.
- Los subtítulos van en `subtitles/`; el resto de la biblioteca está en `.gitignore`.
- Los scripts deben funcionar en Windows, Linux y macOS; usa `pathlib` y `subprocess` con listas.
- En la CLI, `--library`, `--player`, `--mkvmerge` y `--mkvpropedit` van antes del subcomando;
  `--inbox` va después de `organize`.
- Para cambios de comportamiento, añade un test.
- No edites a mano los CSV/ORDEN/M3U: ejecuta `write_state()` mediante `organize`, `verify` o
  `init`.

## Publicación con historial limpio

**Nunca publiques un commit que contenga datos personales**, aunque el árbol actual esté limpio:
el historial también se publica. Si aparece una ruta, SSID, token o IP personal en cualquier
commit, reescribe el historial antes de hacer push.

El flujo previsto (el padre reescribirá `.git` y creará el commit limpio; no ejecutes un reset
desde este documento) es:

```bash
git status --short
git add -A
git commit -m "Initial cross-platform toolkit"

# Revisa el historial completo antes de publicar.
# Puedes usar gitleaks/trufflehog o revisar manualmente rutas, SSID, tokens e IPs.
# No pegues valores reales en este documento.
git log -p --all

python3 -m unittest discover -s tests -v
gh repo create Juan-qwerty/rebuild-of-naruto-toolkit --public --source . --push
```

Antes de publicar, revisa también que `git status` no incluya videos, binarios, logs ni datos
personales y que los 74 subtítulos estén trackeados.
