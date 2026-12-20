#!/usr/bin/env python3
"""Rebuild of Naruto Toolkit.

Cross-platform helper to organize, verify and play Rebuild of Naruto episodes.
It does not download videos: use Motrix/Sync for that.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

APP_NAME = "Rebuild of Naruto Toolkit"
VERSION = "1.3.0"
EXPECTED_EPISODES = 74
EXPECTED_SUBTITLES = 74
ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
SUBTITLE_DIR = ROOT / "subtitles"
DEFAULT_LIBRARY = ROOT
VIDEO_EXTS = {".mkv", ".mp4", ".avi", ".m4v", ".mov"}
PARTIAL_SUFFIXES = (".aria2", ".crdownload", ".part", ".partial")
SEASON_RE = re.compile(r"^Season (\d{2})$")
SET1_RE = re.compile(r"(?i)Naruto\s+(\d)([a-f])\b")
KAKASHI_RE = re.compile(r"(?i)Kakashi\s+Gaiden\s+(\d+)([a-f])\b")
KAKASHI_PARTS = {"1a": "S03E01", "2a": "S03E02", "3a": "S03E03"}
SHIPPUDEN_RE = re.compile(r"(?i)Naruto\s+Shippuden\s+(\d+)([a-f])\b")
SET4_PARTS = {
    "1a": "S04E01", "1b": "S04E02", "1c": "S04E03",
    "2a": "S04E04", "2b": "S04E05", "2c": "S04E06",
    "3a": "S04E07", "3b": "S04E08",
    "4a": "S04E09", "4b": "S04E10",
    "5a": "S04E11", "5b": "S04E12", "5c": "S04E13",
    "6a": "S04E14", "6b": "S04E15", "6c": "S04E16",
    "7a": "S04E17", "7b": "S04E18",
    "8a": "S04E19", "8b": "S04E20",
    "9a": "S04E21", "9b": "S04E22", "9c": "S04E23",
}
TITLE_ALIASES = {
    "S04E01": ("The First Exam",),
    "S04E02": ("The Second Exam",),
}
SXXEYY_RE = re.compile(r"(?i)S(\d{1,2})\s*[._ -]?E(\d{1,2})")
NX_RE = re.compile(r"(?i)(?:^|[^0-9])(\d{1,2})x(\d{1,2})(?:[^0-9]|$)")
SOURCE_NUM_RE = re.compile(r"(?i)Naruto\s+(\d{1,2})\s*a?\b")
SET1_ARC_NAMES = {
    1: "Arc 1 - Childhood",
    2: "Arc 2 - Graduation",
    3: "Arc 3 - The Land of Waves",
    4: "Arc 4 - Team 7",
    5: "Arc 5 - The Chunin Exams",
    6: "Arc 6 - Search for Tsunade",
    7: "Arc 7 - Sasuke Retrieval Mission",
}


class ToolkitError(RuntimeError):
    pass


@dataclass
class Episode:
    season: int
    episode: int
    code: str
    title: str
    source_part: str
    expected_gb: Optional[float]
    subtitle: str
    source_name: str = ""

    @property
    def base(self) -> str:
        return f"Rebuild of Naruto - {self.code} - {self.title}"

    @property
    def target_base(self) -> str:
        if self.source_name:
            return Path(self.source_name).stem
        return self.base

    @property
    def subtitle_path(self) -> Path:
        return ROOT / self.subtitle

    @property
    def norm_title(self) -> str:
        return normalize(self.title)

    @property
    def arc_name(self) -> str:
        if not self.source_part or not self.source_part[0].isdigit():
            return ""
        return SET1_ARC_NAMES.get(int(self.source_part[0]), "")


@dataclass
class Match:
    episode: Episode
    reason: str
    warnings: list[str] = field(default_factory=list)


@dataclass
class Check:
    ok: bool
    detail: str = ""
    verified: bool = True


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def title_in_text(title: str, norm_text: str) -> bool:
    if not title:
        return True
    return re.search(r"(^| )" + re.escape(title) + r"( |$)", norm_text) is not None


def title_matches(ep: Episode, norm_text: str) -> bool:
    title = ep.norm_title
    if title_in_text(title, norm_text):
        return True
    # Source files such as "Kakashi Gaiden 2a - ANBU Days" omit the leading
    # "Kakashi" from the episode title ("Kakashi ANBU Days").
    if title.startswith("kakashi "):
        rest = title[len("kakashi "):].strip()
        if len(rest) >= 4 and title_in_text(rest, norm_text):
            return True
    # Source names for the first two Set 4 episodes say "Exam" while the
    # episode list says "Test".
    for alias in TITLE_ALIASES.get(ep.code, ()):
        if title_in_text(normalize(alias), norm_text):
            return True
    return False


def resolve_path(value: str) -> Path:
    return Path(value).expanduser().resolve()


def human_gb(path: Path) -> float:
    return path.stat().st_size / (1024 ** 3)


def is_partial_download(path: Path) -> bool:
    """True for in-progress downloads and for videos with an aria2 sidecar.

    Motrix/aria2 writes directly to the final ``.mkv`` while it downloads and keeps
    a sibling ``.mkv.aria2`` control file. Moving that MKV would break the download,
    so the organizer must ignore it until the sidecar disappears.
    """
    name = path.name.lower()
    if path.suffix.lower() in PARTIAL_SUFFIXES:
        return True
    if any(name.endswith(suffix) for suffix in PARTIAL_SUFFIXES):
        return True
    return any(
        path.with_name(path.name + suffix).exists() for suffix in PARTIAL_SUFFIXES
    )


def load_episodes() -> tuple[list[Episode], dict[str, Episode], dict[str, Episode]]:
    episodes: list[Episode] = []
    with open(DATA_DIR / "episodes.csv", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh, delimiter=";"):
            expected = row.get("expected_gb", "").strip()
            episodes.append(
                Episode(
                    season=int(row["season"]),
                    episode=int(row["episode"]),
                    code=row["code"].strip(),
                    title=row["title"].strip(),
                    source_part=row.get("source_part", "").strip(),
                    expected_gb=float(expected) if expected else None,
                    subtitle=row["subtitle"].strip(),
                )
            )

    sources: dict[str, dict[str, str]] = {}
    with open(DATA_DIR / "set1_sources.csv", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh, delimiter=";"):
            sources[row["code"].strip()] = {
                "part": row["part"].strip(),
                "source_name": row["source_name"].strip(),
                "expected_gb": row.get("expected_gb", "").strip(),
            }

    episodes.sort(key=lambda ep: (ep.season, ep.episode))
    by_code: dict[str, Episode] = {}
    for ep in episodes:
        src = sources.get(ep.code)
        if src:
            ep.source_name = src["source_name"]
            if src["expected_gb"]:
                ep.expected_gb = float(src["expected_gb"])
        by_code[ep.code] = ep

    set1_by_part: dict[str, Episode] = {}
    for ep in episodes:
        if ep.source_part:
            set1_by_part[ep.source_part.lower()] = ep

    return episodes, by_code, set1_by_part


def match_episode(
    filename: str,
    episodes: list[Episode],
    by_code: dict[str, Episode],
    set1_by_part: dict[str, Episode],
) -> Optional[Match]:
    name = Path(filename).stem
    norm = normalize(name)

    part_match = SET1_RE.search(name)
    if part_match:
        part = (part_match.group(1) + part_match.group(2)).lower()
        ep = set1_by_part.get(part)
        if ep:
            warnings = []
            if not title_matches(ep, norm):
                warnings.append(
                    f"El archivo dice {part} pero el título no coincide con «{ep.title}»."
                )
            return Match(ep, f"Set 1: {part}", warnings)

    kakashi_match = KAKASHI_RE.search(name)
    if kakashi_match:
        part = (kakashi_match.group(1) + kakashi_match.group(2)).lower()
        code = KAKASHI_PARTS.get(part)
        ep = by_code.get(code) if code else None
        if ep:
            warnings = []
            if not title_matches(ep, norm):
                warnings.append(
                    f"El archivo dice Kakashi Gaiden {part} pero el título no coincide "
                    f"con «{ep.title}»."
                )
            return Match(ep, f"Set 3: Kakashi Gaiden {part}", warnings)

    shippuden_match = SHIPPUDEN_RE.search(name)
    if shippuden_match:
        part = (shippuden_match.group(1) + shippuden_match.group(2)).lower()
        code = SET4_PARTS.get(part)
        ep = by_code.get(code) if code else None
        if ep:
            warnings = []
            if not title_matches(ep, norm):
                warnings.append(
                    f"El archivo dice Naruto Shippuden {part} pero el título no coincide "
                    f"con «{ep.title}»."
                )
            return Match(ep, f"Set 4: Naruto Shippuden {part}", warnings)

    m = SXXEYY_RE.search(name)
    if m:
        code = f"S{int(m.group(1)):02d}E{int(m.group(2)):02d}"
        ep = by_code.get(code)
        if ep:
            return Match(ep, code)

    m = NX_RE.search(name)
    if m:
        code = f"S{int(m.group(1)):02d}E{int(m.group(2)):02d}"
        ep = by_code.get(code)
        if ep:
            return Match(ep, code)

    candidates = []
    for ep in episodes:
        if len(ep.norm_title) >= 4 and title_matches(ep, norm):
            candidates.append(ep)
    if len(candidates) == 1:
        return Match(candidates[0], "título")
    if len(candidates) > 1:
        candidates.sort(key=lambda ep: len(ep.norm_title), reverse=True)
        if len(candidates[0].norm_title) > len(candidates[1].norm_title):
            return Match(candidates[0], "título más largo")
        return None

    m = SOURCE_NUM_RE.search(name)
    if m:
        number = int(m.group(1))
        if 1 <= number <= len(episodes):
            return Match(
                episodes[number - 1],
                f"número de origen {number}",
                ["Coincidencia por número; verifica que el contenido sea el correcto."],
            )

    return None


def tool_path(name: str, explicit: Optional[str] = None) -> Optional[str]:
    if explicit:
        path = Path(explicit).expanduser()
        if path.is_file():
            return str(path)
        found = shutil.which(explicit)
        if found:
            return found
        return None
    env_name = name.upper()
    if os.environ.get(env_name):
        path = Path(os.environ[env_name]).expanduser()
        if path.is_file():
            return str(path)
    suffix = ".exe" if os.name == "nt" else ""
    candidates = [
        ROOT / "tools" / "MKVToolNix" / (name + suffix),
        ROOT / "Herramientas" / "MKVToolNix" / (name + suffix),
    ]
    if os.name == "nt":
        for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = os.environ.get(variable)
            if base:
                candidates.append(Path(base) / "MKVToolNix" / (name + suffix))
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return shutil.which(name)


def run_command(cmd: list[str], timeout: Optional[int] = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def mkv_json(path: Path, mkvmerge: str) -> dict:
    try:
        result = run_command([mkvmerge, "-J", str(path)], timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ToolkitError(f"No pude ejecutar mkvmerge para {path.name}: {exc}") from exc
    if result.returncode not in (0, 1):
        raise ToolkitError(f"mkvmerge no pudo leer {path.name}: {result.stdout[-500:]}")
    text = (result.stdout or "").lstrip("\ufeff").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ToolkitError(f"Salida JSON inválida de mkvmerge para {path.name}: {exc}") from exc


def check_size(ep: Episode, path: Path) -> Check:
    if not ep.expected_gb:
        return Check(True, "sin tamaño de referencia")
    actual = human_gb(path)
    ratio = actual / ep.expected_gb
    if ratio < 0.75:
        return Check(
            False,
            f"tamaño sospechoso: {actual:.2f} GB frente a {ep.expected_gb:.1f} GB ({ratio:.0%})",
        )
    return Check(True, f"{actual:.2f}/{ep.expected_gb:.1f} GB")


def check_structure(path: Path, mkvmerge: Optional[str], timeout: int = 1800) -> Check:
    if path.suffix.lower() != ".mkv":
        return Check(True, "no aplica: no es MKV")
    if not mkvmerge:
        return Check(
            False,
            "no verificado: mkvmerge no encontrado (instala MKVToolNix)",
            verified=False,
        )
    temp_root = Path(tempfile.mkdtemp(prefix="naruto-verify-"))
    output = temp_root / "check.mkv"
    try:
        free = shutil.disk_usage(temp_root).free
        if free < path.stat().st_size * 1.2:
            return Check(
                False,
                "no verificado: no hay espacio temporal suficiente",
                verified=False,
            )
        result = run_command(
            [mkvmerge, "--ui-language", "en", "-o", str(output), str(path)],
            timeout=timeout,
        )
        text = result.stdout or ""
        structure_errors = text.count("Error in the Matroska file structure")
        resyncs = text.count("Resyncing")
        if structure_errors or resyncs or result.returncode == 2:
            return Check(
                False,
                f"estructura dañada (exit {result.returncode}, errores {structure_errors}, resyncs {resyncs})",
            )
        if result.returncode == 1:
            return Check(True, "aviso de mkvmerge, sin errores de estructura")
        return Check(True, "estructura OK")
    except subprocess.TimeoutExpired:
        return Check(False, "no verificado: tiempo de verificación agotado", verified=False)
    except OSError as exc:
        return Check(
            False,
            f"no verificado: no pude ejecutar mkvmerge ({exc})",
            verified=False,
        )
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


def set_japanese_default(
    path: Path,
    mkvmerge: Optional[str],
    mkvpropedit: Optional[str],
    dry_run: bool = False,
) -> None:
    if path.suffix.lower() != ".mkv":
        return
    if not mkvmerge or not mkvpropedit:
        print("  Aviso: falta MKVToolNix; no se pudo marcar el audio japonés.")
        return
    try:
        data = mkv_json(path, mkvmerge)
    except ToolkitError as exc:
        print(f"  Aviso: {exc}")
        return
    tracks = data.get("tracks", [])
    audio = [t for t in tracks if t.get("type") == "audio"]
    if not audio:
        return
    jpn_index = None
    for index, track in enumerate(audio):
        lang = (track.get("properties") or {}).get("language", "")
        if lang in ("jpn", "ja"):
            jpn_index = index
            break
    if jpn_index is None:
        print("  Aviso: no se encontró pista de audio japonés.")
        return
    args = [str(path)]
    changed = False
    for index, track in enumerate(audio):
        desired = 1 if index == jpn_index else 0
        current = 1 if (track.get("properties") or {}).get("default_track") else 0
        if desired != current:
            args += ["--edit", f"track:a{index + 1}", "--set", f"flag-default={desired}"]
            changed = True
    subtitles = [t for t in tracks if t.get("type") == "subtitles"]
    for index, track in enumerate(subtitles):
        if (track.get("properties") or {}).get("default_track"):
            args += ["--edit", f"track:s{index + 1}", "--set", "flag-default=0"]
            changed = True
    if not changed:
        return
    if dry_run:
        print("  [dry-run] marcaría audio japonés como predeterminado.")
        return
    try:
        result = run_command([mkvpropedit] + args, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"  Aviso: no pude ejecutar mkvpropedit: {exc}")
        return
    if result.returncode != 0:
        print(f"  Aviso: mkvpropedit falló: {result.stdout[-300:]}")
    else:
        print("  Audio japonés marcado como predeterminado.")


def target_paths(ep: Episode, library: Path, ext: str) -> tuple[Path, Path, Path]:
    season_dir = library / f"Season {ep.season:02d}"
    base = ep.target_base
    return season_dir, season_dir / (base + ext), season_dir / (base + ".spa.srt")


def library_video_map(
    library: Path,
    episodes: list[Episode],
    by_code: Optional[dict[str, Episode]] = None,
    set1_by_part: Optional[dict[str, Episode]] = None,
) -> dict[str, Path]:
    """Map episode codes to the best actual video file in the library.

    This makes CSV/ORDEN/M3U reflect reality even when a file was renamed manually
    or uses the generic ``Rebuild of Naruto - SxxEyy - Title`` convention instead
    of the Set 1 source name.
    """
    if by_code is None:
        by_code = {ep.code: ep for ep in episodes}
    if set1_by_part is None:
        set1_by_part = {
            ep.source_part.lower(): ep for ep in episodes if ep.source_part
        }
    candidates: dict[str, list[tuple[int, str, Path]]] = {}
    for video in collect_videos(library, []):
        matched = match_episode(video.name, episodes, by_code, set1_by_part)
        if not matched:
            continue
        ep = matched.episode
        stem = video.stem.casefold()
        if stem == ep.target_base.casefold():
            rank = 0
        elif stem == ep.base.casefold():
            rank = 1
        else:
            rank = 2
        candidates.setdefault(ep.code, []).append((rank, str(video).casefold(), video))
    result: dict[str, Path] = {}
    for code, items in candidates.items():
        result[code] = min(items, key=lambda item: (item[0], item[1]))[2]
    return result


def playlist_videos(
    library: Path,
    episodes: list[Episode],
    by_code: Optional[dict[str, Episode]] = None,
    set1_by_part: Optional[dict[str, Episode]] = None,
) -> list[Path]:
    videos = library_video_map(library, episodes, by_code, set1_by_part)
    return [videos[ep.code] for ep in episodes if ep.code in videos]


def move_to(dir_path: Path, path: Path, suffix: str = "") -> Path:
    dir_path.mkdir(parents=True, exist_ok=True)
    base = path.stem + suffix
    destination = dir_path / (base + path.suffix)
    if destination.exists():
        destination = dir_path / (base + " " + time_stamp() + path.suffix)
    shutil.move(str(path), str(destination))
    sidecar = path.with_name(path.stem + ".spa.srt")
    if sidecar.exists():
        side_dest = dir_path / (base + ".spa.srt")
        if side_dest.exists():
            side_dest = dir_path / (base + " " + time_stamp() + ".spa.srt")
        shutil.move(str(sidecar), str(side_dest))
    return destination


def time_stamp() -> str:
    from datetime import datetime

    return datetime.now().strftime("%Y%m%d-%H%M%S")


def collect_inbox_videos(inboxes: Iterable[Path]) -> list[Path]:
    videos: list[Path] = []
    for inbox in inboxes:
        if inbox.is_dir():
            videos.extend(
                p
                for p in inbox.rglob("*")
                if p.is_file()
                and p.suffix.lower() in VIDEO_EXTS
                and not is_partial_download(p)
            )
    unique: dict[Path, Path] = {}
    for path in videos:
        unique[path.resolve()] = path
    return sorted(unique.values(), key=lambda p: str(p).lower())


def collect_videos(library: Path, inboxes: Iterable[Path]) -> list[Path]:
    videos = collect_inbox_videos(inboxes)
    if library.is_dir():
        for season in library.iterdir():
            if season.is_dir() and SEASON_RE.match(season.name):
                videos.extend(
                    p
                    for p in season.iterdir()
                    if p.is_file()
                    and p.suffix.lower() in VIDEO_EXTS
                    and not is_partial_download(p)
                )
    unique: dict[Path, Path] = {}
    for path in videos:
        unique[path.resolve()] = path
    return sorted(unique.values(), key=lambda p: str(p).lower())


def find_partial_downloads(directories: Iterable[Path]) -> list[Path]:
    partials: list[Path] = []
    for directory in directories:
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if not path.is_file():
                continue
            if any(part in {".git", "__pycache__", ".venv", "venv"} for part in path.parts):
                continue
            if is_partial_download(path):
                partials.append(path)
    unique: dict[Path, Path] = {}
    for path in partials:
        unique[path.resolve()] = path
    return sorted(unique.values(), key=lambda p: str(p).lower())


def inbox_dirs(library: Path, explicit: Optional[str] = None) -> list[Path]:
    if explicit:
        return [Path(explicit).expanduser()]
    dirs = [library / "Inbox", library / "Nuevos capitulos"]
    # The old Windows layout kept the library in "Rebuild of Naruto\" and the
    # inbox next to it. Accept that layout without requiring --inbox.
    if library.name.casefold() == "rebuild of naruto":
        dirs.append(library.parent / "Nuevos capitulos")
    unique: dict[Path, Path] = {}
    for directory in dirs:
        if directory.exists():
            unique[directory.resolve()] = directory
    return list(unique.values())


def copy_subtitle(ep: Episode, target_subtitle: Path, dry_run: bool = False) -> None:
    source = ep.subtitle_path
    if not source.is_file():
        print(f"  Aviso: falta el subtítulo maestro {source}")
        return
    if target_subtitle.exists():
        return
    if dry_run:
        print(f"  [dry-run] copiaría subtítulo -> {target_subtitle.name}")
        return
    target_subtitle.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target_subtitle)
    print(f"  Subtítulo copiado: {target_subtitle.name}")


def organize(args: argparse.Namespace) -> int:
    library = resolve_path(args.library)
    episodes, by_code, set1_by_part = load_episodes()
    mkvmerge = tool_path("mkvmerge", args.mkvmerge)
    mkvpropedit = tool_path("mkvpropedit", args.mkvpropedit)
    inboxes = inbox_dirs(library, args.inbox)
    for partial in find_partial_downloads(inboxes):
        if partial.suffix.lower() in VIDEO_EXTS:
            print(f"Aviso: descarga parcial ignorada: {partial.name}")
    videos = collect_videos(library, inboxes)
    if not videos:
        print("No hay videos nuevos en la biblioteca.")
        if not args.dry_run:
            write_state(library, episodes, by_code, set1_by_part)
        return 0

    existing = library_video_map(library, episodes, by_code, set1_by_part)
    active_motrix = motrix_active_paths()
    stats = {
        "moved": 0,
        "duplicates": 0,
        "corrupt": 0,
        "skipped": 0,
        "failed": 0,
        "unverified": 0,
    }
    for video in videos:
        if os.path.normcase(str(video.resolve())) in active_motrix:
            print(f"Aviso: descarga activa en Motrix; espera a que termine: {video.name}")
            stats["skipped"] += 1
            continue
        size_mb = video.stat().st_size / (1024 ** 2)
        if size_mb < args.min_size_mb:
            print(f"Aviso: {video.name} es demasiado pequeño ({size_mb:.1f} MB); no se toca.")
            stats["failed"] += 1
            continue

        matched = match_episode(video.name, episodes, by_code, set1_by_part)
        if not matched:
            print(f"No pude identificar: {video.name}")
            stats["failed"] += 1
            continue
        ep = matched.episode
        for warning in matched.warnings:
            print(f"Aviso: {warning}")
        print(f"Detectado: {video.name} -> {ep.code} - {ep.title} ({matched.reason})")

        season_dir, target_video, target_subtitle = target_paths(ep, library, video.suffix.lower())
        current = existing.get(ep.code)
        if current and current.resolve() == video.resolve():
            current_subtitle = current.with_name(current.stem + ".spa.srt")
            copy_subtitle(ep, current_subtitle, args.dry_run)
            set_japanese_default(current, mkvmerge, mkvpropedit, args.dry_run)
            if not args.no_structure and not mkvmerge:
                print(
                    "  Aviso: No verificado; falta mkvmerge. El archivo se queda "
                    "en su sitio."
                )
                stats["unverified"] += 1
            else:
                stats["skipped"] += 1
            continue

        if not args.no_size:
            size_check = check_size(ep, video)
            if not size_check.ok:
                print(f"  {size_check.detail}")
                if args.dry_run:
                    print(f"  [dry-run] movería a Corruptos: {video.name}")
                else:
                    destination = move_to(library / "Corruptos", video, " (danado)")
                    print(f"  Movido a Corruptos: {destination.name}")
                stats["corrupt"] += 1
                continue

        if not args.no_structure:
            print("  Verificando estructura Matroska...")
            structure = check_structure(video, mkvmerge)
            print(f"  {structure.detail}")
            if not structure.ok:
                if not structure.verified:
                    print(
                        "  Aviso: No verificado; el archivo se queda donde está. "
                        "Instala MKVToolNix, libera espacio temporal o usa --no-structure."
                    )
                    stats["unverified"] += 1
                    continue
                if args.dry_run:
                    print(f"  [dry-run] movería a Corruptos: {video.name}")
                else:
                    destination = move_to(library / "Corruptos", video, " (danado)")
                    print(f"  Movido a Corruptos: {destination.name}")
                stats["corrupt"] += 1
                continue

        if current:
            if abs(current.stat().st_size - video.stat().st_size) < 1024 * 1024:
                print(f"  Duplicado de {ep.code}; se mueve a Duplicados.")
                if not args.dry_run:
                    destination = move_to(library / "Duplicados", video)
                    print(f"  Movido a Duplicados: {destination.name}")
                stats["duplicates"] += 1
            else:
                print(
                    f"  Ya existe {ep.code} en {current.name} con otro tamaño; no se mueve. "
                    "Revisa cuál conservar."
                )
                stats["skipped"] += 1
            continue

        if target_video.exists():
            if is_partial_download(target_video):
                print(
                    f"  Hay una descarga parcial en {target_video.name}; "
                    "espera a que termine antes de organizar."
                )
                stats["skipped"] += 1
                continue
            existing_size = target_video.stat().st_size
            if abs(existing_size - video.stat().st_size) < 1024 * 1024:
                print(f"  Duplicado de {ep.code}; se mueve a Duplicados.")
                if not args.dry_run:
                    destination = move_to(library / "Duplicados", video)
                    print(f"  Movido a Duplicados: {destination.name}")
                stats["duplicates"] += 1
            else:
                print(
                    f"  Ya existe {ep.code} con otro tamaño; no se mueve. "
                    "Revisa cuál conservar."
                )
                stats["skipped"] += 1
            continue

        if args.dry_run:
            print(f"  [dry-run] movería a {target_video}")
            print(f"  [dry-run] copiaría subtítulo -> {target_subtitle.name}")
            print("  [dry-run] marcaría audio japonés.")
            stats["moved"] += 1
            continue

        season_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(video), str(target_video))
        copy_subtitle(ep, target_subtitle)
        set_japanese_default(target_video, mkvmerge, mkvpropedit)
        existing[ep.code] = target_video
        print(f"  Colocado: {target_video.name}")
        stats["moved"] += 1

    if not args.dry_run:
        write_state(library, episodes, by_code, set1_by_part)
    print(
        "\nResultado: {moved} colocados, {duplicates} duplicados, "
        "{corrupt} dañados, {skipped} omitidos, {failed} con avisos, "
        "{unverified} no verificados.".format(**stats)
    )
    return 0 if stats["corrupt"] + stats["failed"] + stats["unverified"] == 0 else 1


def write_state(
    library: Path,
    episodes: list[Episode],
    by_code: Optional[dict[str, Episode]] = None,
    set1_by_part: Optional[dict[str, Episode]] = None,
) -> None:
    library.mkdir(parents=True, exist_ok=True)
    videos = library_video_map(library, episodes, by_code, set1_by_part)

    map_path = library / "Mapa de episodios.csv"
    with open(map_path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(
            [
                "Temporada",
                "Episodio",
                "Titulo",
                "Tamaño esperado (GB)",
                "Tamaño real (GB)",
                "Subtitulo español",
                "Video descargado",
                "Archivo en biblioteca",
            ]
        )
        for ep in episodes:
            video = videos.get(ep.code)
            subtitle_base = video.stem if video else ep.target_base
            writer.writerow(
                [
                    f"Season {ep.season:02d}",
                    ep.code,
                    ep.title,
                    f"{ep.expected_gb:.1f}" if ep.expected_gb else "",
                    f"{human_gb(video):.2f}" if video else "",
                    subtitle_base + ".spa.srt",
                    "Sí" if video else "No",
                    video.name if video else "",
                ]
            )

    source_path = library / "Mapa de origen - Set 1.csv"
    with open(source_path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(
            [
                "Arco",
                "Archivo de origen",
                "Episodio",
                "Titulo",
                "Tamaño esperado (GB)",
                "Tamaño real (GB)",
                "Descargado",
            ]
        )
        for ep in episodes:
            if not ep.source_part:
                continue
            video = videos.get(ep.code)
            writer.writerow(
                [
                    ep.arc_name,
                    ep.source_name,
                    ep.code,
                    ep.title,
                    f"{ep.expected_gb:.1f}" if ep.expected_gb else "",
                    f"{human_gb(video):.2f}" if video else "",
                    "Sí" if video else "No",
                ]
            )

    order_path = library / "ORDEN DE CAPITULOS.txt"
    lines = ["REBUILD OF NARUTO - SET 1", "Orden de la página de descarga", ""]
    next_marked = False
    has_videos = False
    uses_source_names = True
    for ep in episodes:
        if not ep.source_part:
            continue
        video = videos.get(ep.code)
        mark = "[x]" if video else "[ ]"
        size = f"{ep.expected_gb:.1f} GB" if ep.expected_gb else "tamaño desconocido"
        line = f"{mark} {ep.source_part} - {ep.title}  ->  {ep.code}  ({size})"
        if video:
            has_videos = True
            if video.stem != ep.target_base:
                uses_source_names = False
        if not video and not next_marked:
            line += "  <-- SIGUIENTE"
            next_marked = True
        lines.append(line)
    lines.append("")
    if not next_marked:
        lines.append("SET 1 COMPLETO.")
    if has_videos and uses_source_names:
        lines.append('Los [x] ya están en "Season 01" con el mismo nombre que la página.')
    elif has_videos:
        lines.append('Los [x] están en la biblioteca; consulta "Archivo en biblioteca" en el CSV.')
    lines.append("Los [ ] son los que faltan por descargar.")
    order_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    playlist_path = library / "Ver en orden.m3u"
    playlist = ["#EXTM3U"]
    for ep in episodes:
        video = videos.get(ep.code)
        if not video:
            continue
        try:
            relative = video.relative_to(library).as_posix()
        except ValueError:
            relative = os.path.relpath(video, library).replace(os.sep, "/")
        playlist.append(f"#EXTINF:-1,{ep.code} - {ep.title}")
        playlist.append(relative)
    playlist_path.write_text("\n".join(playlist) + "\n", encoding="utf-8")


def verify(args: argparse.Namespace) -> int:
    library = resolve_path(args.library)
    episodes, by_code, set1_by_part = load_episodes()
    mkvmerge = tool_path("mkvmerge", args.mkvmerge)
    inboxes = inbox_dirs(library)
    pending = collect_inbox_videos(inboxes)
    if pending:
        print(
            f"Aviso: Hay {len(pending)} videos pendientes en Inbox; ejecuta organize."
        )
    scan_dirs = inboxes + [
        library / f"Season {season:02d}" for season in sorted({ep.season for ep in episodes})
    ]
    for partial in find_partial_downloads(scan_dirs):
        if partial.suffix.lower() in VIDEO_EXTS:
            print(f"Aviso: descarga parcial ignorada: {partial.name}")
    videos = collect_videos(library, [])
    if not videos:
        print("No hay videos en la biblioteca.")
        write_state(library, episodes, by_code, set1_by_part)
        return 0

    best = library_video_map(library, episodes, by_code, set1_by_part)
    bad: list[tuple[Path, Episode, str]] = []
    duplicates: list[Path] = []
    unmatched: list[Path] = []
    unverified: list[Path] = []
    omitted = 0
    print(f"Verificando {len(videos)} archivos. Puede tardar varios minutos...\n")
    if not args.no_structure and not mkvmerge:
        print(
            "Aviso: mkvmerge no encontrado; los MKV quedarán como No verificado. "
            "Instala MKVToolNix o usa --no-structure.\n"
        )
    for video in videos:
        matched = match_episode(video.name, episodes, by_code, set1_by_part)
        if not matched:
            unmatched.append(video)
            print(f"? | {video.name} | no identificado")
            continue
        ep = matched.episode
        preferred = best.get(ep.code)
        if preferred and preferred.resolve() != video.resolve():
            duplicates.append(video)
            print(
                f"{ep.code} | Duplicado        | {human_gb(video):6.2f} GB | "
                f"se conserva {preferred.name} | {video.name}"
            )
            continue
        size = check_size(ep, video)
        subtitle = video.with_name(video.stem + ".spa.srt")
        subtitle_ok = subtitle.is_file()
        structure_detail = "no comprobada"
        if not size.ok:
            result = "Tamaño bajo"
            bad.append((video, ep, result))
        elif args.no_structure:
            if not subtitle_ok:
                result = "Falta subtítulo"
                bad.append((video, ep, result))
            else:
                result = "Omitida"
                structure_detail = "omitida por --no-structure"
                omitted += 1
        else:
            structure = check_structure(video, mkvmerge)
            structure_detail = structure.detail
            if structure.ok:
                if not subtitle_ok:
                    result = "Falta subtítulo"
                    bad.append((video, ep, result))
                else:
                    result = "OK"
            elif structure.verified:
                result = "Estructura dañada"
                bad.append((video, ep, result))
            elif not subtitle_ok:
                result = "Falta subtítulo"
                bad.append((video, ep, result))
            else:
                result = "No verificado"
                unverified.append(video)
        print(
            f"{ep.code} | {result:16} | {human_gb(video):6.2f} GB | "
            f"{structure_detail} | subtítulo={'OK' if subtitle_ok else 'FALTA'} | {video.name}"
        )

    if args.quarantine:
        for video, ep, reason in bad:
            if reason == "Falta subtítulo":
                print(
                    f"No se mueve {video.name}: el video no está dañado. "
                    "Ejecuta organize para copiar el subtítulo."
                )
                continue
            destination = move_to(library / "Corruptos", video, " (danado)")
            print(f"Movido a Corruptos: {destination.name} ({reason})")
        for video in duplicates:
            destination = move_to(library / "Duplicados", video)
            print(f"Movido a Duplicados: {destination.name}")
    write_state(library, episodes, by_code, set1_by_part)

    problems = len(bad) + len(duplicates) + len(unmatched) + len(unverified)
    ok_count = max(0, len(videos) - problems - omitted)
    print(
        f"\nResumen: {len(videos)} archivos | OK {ok_count} | "
        f"problemas {len(bad)} | duplicados {len(duplicates)} | "
        f"no identificados {len(unmatched)} | no verificados {len(unverified)} | "
        f"omitidas {omitted}"
    )
    if bad and not args.quarantine:
        print(
            "Usa --quarantine para mover los dañados a Corruptos "
            "(los que solo carecen de subtítulo no se mueven)."
        )
    if duplicates and not args.quarantine:
        print("Usa --quarantine para mover los duplicados a Duplicados.")
    if unverified:
        print("Instala MKVToolNix o libera espacio temporal y vuelve a ejecutar verify.")
    return 0 if problems == 0 else 1


def player_kind(path: str) -> str:
    name = Path(path).name.casefold()
    if "vlc" in name:
        return "vlc"
    if "mpv" in name:
        return "mpv"
    return "custom"


def find_player(explicit: Optional[str]) -> tuple[Optional[str], str]:
    if explicit:
        expanded = str(Path(explicit).expanduser())
        if Path(expanded).is_file():
            return expanded, player_kind(expanded)
        found = shutil.which(explicit)
        if found:
            return found, player_kind(found)
        return None, ""
    candidates = [
        ("vlc", "vlc"),
        ("mpv", "mpv"),
    ]
    if os.name == "nt":
        candidates = [
            (r"C:\Program Files\VideoLAN\VLC\vlc.exe", "vlc"),
            (r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe", "vlc"),
            (r"C:\Program Files\mpv\mpv.exe", "mpv"),
            (r"C:\Program Files (x86)\mpv\mpv.exe", "mpv"),
            ("vlc.exe", "vlc"),
            ("mpv.exe", "mpv"),
        ]
    elif sys.platform == "darwin":
        candidates = [
            ("/Applications/VLC.app/Contents/MacOS/VLC", "vlc"),
            ("/opt/homebrew/bin/mpv", "mpv"),
            ("/usr/local/bin/mpv", "mpv"),
            ("vlc", "vlc"),
            ("mpv", "mpv"),
        ]
    for path, kind in candidates:
        if os.path.isabs(path) and Path(path).is_file():
            return path, kind
        found = shutil.which(path)
        if found:
            return found, kind
    return None, ""


def build_player_command(player: str, kind: str, videos: list[Path]) -> list[str]:
    if kind == "vlc":
        return [
            player,
            "--audio-language=jpn,ja",
            "--sub-language=spa,es",
            "--sub-autodetect-file",
        ] + [str(video) for video in videos]
    if kind == "mpv":
        return [
            player,
            "--alang=ja,jpn",
            "--slang=es,spa",
            "--sub-auto=all",
        ] + [str(video) for video in videos]
    return [player] + [str(video) for video in videos]


def play(args: argparse.Namespace) -> int:
    library = resolve_path(args.library)
    episodes, by_code, set1_by_part = load_episodes()
    videos = playlist_videos(library, episodes, by_code, set1_by_part)
    if not videos:
        print("No hay episodios en la biblioteca.")
        return 0
    player, kind = find_player(args.player)
    if args.dry_run:
        if not player:
            player = args.player or "vlc"
            kind = player_kind(player)
            print(
                "Aviso: no encontré VLC/mpv; se muestra el comando planeado. "
                "Instala uno para reproducir."
            )
        print("Orden:")
        for index, video in enumerate(videos, 1):
            print(f"  {index:02d}. {video.name}")
        cmd = build_player_command(player, kind, videos)
        print("Comando:", " ".join(f'"{item}"' if " " in item else item for item in cmd))
        return 0
    if not player:
        print("No encontré VLC ni mpv. Instala uno y vuelve a intentar.")
        return 1
    cmd = build_player_command(player, kind, videos)
    print("Comando:", " ".join(f'"{item}"' if " " in item else item for item in cmd))
    try:
        subprocess.Popen(cmd)
    except OSError as exc:
        raise ToolkitError(f"No pude iniciar el reproductor: {exc}") from exc
    return 0


def motrix_settings_path(explicit: Optional[str] = None) -> Path:
    if explicit:
        return Path(explicit).expanduser()
    override = os.environ.get("MOTRIX_SETTINGS")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "Motrix" / "settings.json"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Motrix" / "settings.json"
    config_home = os.environ.get("XDG_CONFIG_HOME")
    base = Path(config_home).expanduser() if config_home else Path.home() / ".config"
    for candidate in (base / "Motrix" / "settings.json", base / "motrix" / "settings.json"):
        if candidate.exists():
            return candidate
    return base / "Motrix" / "settings.json"


def read_motrix_settings(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ToolkitError(f"No pude leer la configuración de Motrix ({path}): {exc}") from exc


def build_rpc_payload(secret: str, method: str, params: list) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": "toolkit",
        "method": method,
        "params": ["token:" + secret] + params,
    }


def rpc_call(port: int, secret: str, method: str, params: list, timeout: float = 15) -> dict:
    payload = json.dumps(build_rpc_payload(secret, method, params)).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/jsonrpc",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            text = response.read().decode("utf-8-sig")
            data = json.loads(text)
            if not isinstance(data, dict):
                raise ToolkitError("Respuesta inválida de Motrix: no es un objeto JSON.")
            return data
    except urllib.error.URLError as exc:
        raise ToolkitError(f"No pude conectar con Motrix en el puerto {port}: {exc}") from exc
    except TimeoutError as exc:
        raise ToolkitError(f"Motrix no respondió en el puerto {port}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ToolkitError(f"Respuesta inválida de Motrix: {exc}") from exc


def motrix_active_paths(timeout: float = 2.0) -> set[str]:
    """Best-effort list of file paths currently active in Motrix/aria2.

    Motrix 2.5.x can persist download state in SQLite instead of writing a
    ``.aria2`` sidecar next to the video. If Motrix is running, ask its local
    RPC for active downloads so ``organize`` never moves a file being written.
    """
    try:
        settings_path = motrix_settings_path()
        if not settings_path.is_file():
            return set()
        settings = read_motrix_settings(settings_path)
        engine = settings.get("engine") or {}
        if not isinstance(engine, dict):
            return set()
        port = int(engine.get("rpcPort", 16800))
        secret = engine.get("rpcSecret")
        if not secret:
            return set()
        response = rpc_call(
            port,
            str(secret),
            "aria2.tellActive",
            [["files", "status"]],
            timeout=timeout,
        )
        items = response.get("result") or []
    except (ToolkitError, OSError, ValueError, TypeError):
        return set()
    active: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        for entry in item.get("files") or []:
            path = entry.get("path") if isinstance(entry, dict) else None
            if not path:
                continue
            try:
                active.add(os.path.normcase(str(Path(path).expanduser().resolve())))
            except OSError:
                continue
    return active


def is_sync_url(url: str) -> bool:
    host = (urllib.parse.urlparse(url).hostname or "").casefold()
    return host == "sync.com" or host.endswith(".sync.com") or "syncusercontent" in host


def motrix_add(args: argparse.Namespace) -> int:
    if args.name and len(args.urls) > 1:
        raise ToolkitError("--name solo se puede usar con una única URL.")
    parsed_urls: list[tuple[str, urllib.parse.ParseResult]] = []
    for url in args.urls:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https"):
            raise ToolkitError(f"URL no soportada (usa http/https): {url}")
        parsed_urls.append((url, parsed))

    settings_path = motrix_settings_path(getattr(args, "settings", None))
    explicit_connection = args.port is not None and args.secret is not None
    settings: dict = {}
    if settings_path.exists():
        try:
            settings = read_motrix_settings(settings_path)
            if not isinstance(settings, dict):
                raise ToolkitError(
                    f"La configuración de Motrix no es un objeto JSON: {settings_path}"
                )
        except ToolkitError:
            if not explicit_connection:
                raise
            settings = {}
    elif not explicit_connection:
        raise ToolkitError(
            f"No encuentro la configuración de Motrix en {settings_path}. "
            "Abre Motrix al menos una vez, usa --settings o pasa --port y --secret."
        )
    engine = settings.get("engine") or {}
    if not isinstance(engine, dict):
        raise ToolkitError(f"La sección engine de Motrix no es válida: {settings_path}")
    try:
        port = args.port if args.port is not None else int(engine.get("rpcPort", 16800))
    except (TypeError, ValueError) as exc:
        raise ToolkitError(f"rpcPort inválido en {settings_path}: {exc}") from exc
    secret = args.secret if args.secret is not None else engine.get("rpcSecret")
    if not secret:
        raise ToolkitError(
            "No encontré rpcSecret en la configuración de Motrix; pasa --secret."
        )
    secret = str(secret)
    library = resolve_path(args.library)
    target_dir = resolve_path(args.dir) if args.dir else library / "Inbox"

    if not args.dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)
    warned_sync = False
    failed = False
    for url, parsed in parsed_urls:
        if is_sync_url(url) and not args.user_agent and not warned_sync:
            print(
                "Aviso: los enlaces de Sync suelen requerir el mismo User-Agent del "
                "navegador. Añade --user-agent con navigator.userAgent."
            )
            warned_sync = True
        if args.name:
            name = args.name
        else:
            name = Path(urllib.parse.unquote(parsed.path)).name
        # Keep aria2 inside the chosen directory even if the user passes a path.
        name = Path(name).name
        if not name or name in (".", ".."):
            name = "download"
        if not Path(name).suffix:
            print(f"Aviso: «{name}» no tiene extensión; usa --name si es un MKV de Sync.")
        options = {
            "dir": str(target_dir),
            "out": name,
            "continue": "true",
            "split": "16",
            "max-connection-per-server": "16",
            "min-split-size": "4M",
            "max-tries": "10",
            "retry-wait": "10",
            "file-allocation": "none",
            "auto-file-renaming": "false",
            "allow-overwrite": "false",
        }
        if args.user_agent:
            options["user-agent"] = args.user_agent
        if args.referer:
            options["referer"] = args.referer
        if args.dry_run:
            safe_payload = build_rpc_payload("***", "aria2.addUri", [[url], options])
            print(f"[dry-run] {name} -> {target_dir}")
            print(
                "[dry-run] payload: "
                + json.dumps(safe_payload, ensure_ascii=False, sort_keys=True)
            )
            continue
        response = rpc_call(port, secret, "aria2.addUri", [[url], options])
        if "error" in response:
            failed = True
            print(f"Error al añadir {name}: {response['error']}")
        else:
            print(f"Agregado: {name} | GID: {response.get('result')}")
    return 1 if failed else 0


def linux_package_manager() -> str:
    for name in ("pacman", "apt-get", "apt", "dnf"):
        if shutil.which(name):
            return name
    return ""


def doctor(args: argparse.Namespace) -> int:
    print(f"{APP_NAME} v{VERSION}")
    py_ok = sys.version_info >= (3, 10)
    print(
        f"Python: {sys.version.split()[0]} "
        f"({'OK' if py_ok else 'FALTA: se requiere 3.10+'}) | SO: {sys.platform}"
    )
    print(f"Repositorio: {ROOT}")
    print(f"Biblioteca: {resolve_path(args.library)}")

    data_ok = False
    try:
        episodes, _, _ = load_episodes()
        data_ok = len(episodes) == EXPECTED_EPISODES
        if data_ok:
            data_status = "OK"
        elif len(episodes) < EXPECTED_EPISODES:
            data_status = f"FALTAN {EXPECTED_EPISODES - len(episodes)}"
        else:
            data_status = f"SOBRAN {len(episodes) - EXPECTED_EPISODES}"
        print(f"Episodios en datos: {len(episodes)}/{EXPECTED_EPISODES} ({data_status})")
    except Exception as exc:
        print(f"Datos: ERROR ({exc})")
    subtitles = list(SUBTITLE_DIR.rglob("*.spa.srt")) if SUBTITLE_DIR.is_dir() else []
    subtitles_ok = len(subtitles) == EXPECTED_SUBTITLES
    if subtitles_ok:
        subtitle_status = "OK"
    elif len(subtitles) < EXPECTED_SUBTITLES:
        subtitle_status = f"FALTAN {EXPECTED_SUBTITLES - len(subtitles)}"
    else:
        subtitle_status = f"SOBRAN {len(subtitles) - EXPECTED_SUBTITLES}"
    print(f"Subtítulos: {len(subtitles)}/{EXPECTED_SUBTITLES} ({subtitle_status})")

    mkvmerge = tool_path("mkvmerge", getattr(args, "mkvmerge", None))
    mkvpropedit = tool_path("mkvpropedit", getattr(args, "mkvpropedit", None))
    print(f"mkvmerge: {mkvmerge or 'FALTA (instala MKVToolNix)'}")
    print(f"mkvpropedit: {mkvpropedit or 'FALTA (instala MKVToolNix)'}")
    player, kind = find_player(getattr(args, "player", None))
    print(f"Reproductor: {player or 'FALTA (VLC o mpv)'} ({kind or '-'})")

    motrix = motrix_settings_path()
    motrix_ok = motrix.is_file()
    motrix_ready = False
    motrix_detail = str(motrix) if motrix_ok else "FALTA (instala y abre Motrix)"
    if motrix_ok:
        try:
            settings = read_motrix_settings(motrix)
            if not isinstance(settings, dict):
                raise ToolkitError("el JSON no es un objeto")
            engine = settings.get("engine") or {}
            if not isinstance(engine, dict):
                raise ToolkitError("la sección engine no es válida")
            has_secret = bool(engine.get("rpcSecret"))
            motrix_ready = has_secret
            motrix_detail += " (RPC configurado)" if has_secret else " (sin rpcSecret)"
        except ToolkitError as exc:
            motrix_detail += f" (ERROR: {exc})"
    print(f"Motrix settings: {motrix_detail}")

    print("\nSugerencias:")
    suggestions = 0
    if not py_ok:
        suggestions += 1
        print("  Instala Python 3.10 o superior desde https://www.python.org/downloads/")
    if not data_ok:
        suggestions += 1
        print("  Revisa data/episodes.csv y data/set1_sources.csv; ejecuta los tests.")
    if not subtitles_ok:
        suggestions += 1
        print(f"  Revisa subtitles/: se esperan exactamente {EXPECTED_SUBTITLES} SRT.")
    if not mkvmerge or not mkvpropedit:
        suggestions += 1
        if os.name == "nt":
            print("  winget install MoritzBunkus.MKVToolNix")
        elif sys.platform == "darwin":
            print("  brew install mkvtoolnix")
        else:
            manager = linux_package_manager()
            if manager == "pacman":
                print("  sudo pacman -S --needed mkvtoolnix-cli   # Arch/CachyOS")
            elif manager in ("apt-get", "apt"):
                print("  sudo apt install mkvtoolnix              # Debian/Ubuntu")
            elif manager == "dnf":
                print("  sudo dnf install mkvtoolnix              # Fedora")
            else:
                print("  Instala MKVToolNix: https://mkvtoolnix.download/")
    if not player:
        suggestions += 1
        if os.name == "nt":
            print("  winget install VideoLAN.VLC   # o instala mpv")
        elif sys.platform == "darwin":
            print("  brew install --cask vlc       # o brew install mpv")
        else:
            manager = linux_package_manager()
            if manager == "pacman":
                print("  sudo pacman -S --needed vlc   # o mpv")
            elif manager in ("apt-get", "apt"):
                print("  sudo apt install vlc          # o mpv")
            elif manager == "dnf":
                print("  sudo dnf install mpv          # VLC requiere RPM Fusion")
            else:
                print("  Instala VLC o mpv.")
    if not motrix_ok:
        suggestions += 1
        if sys.platform == "darwin":
            print("  brew install --cask motrix    # o descarga el DMG oficial")
        else:
            print("  Instala Motrix y ábrelo una vez: https://github.com/agalwood/Motrix/releases")
            if os.name != "nt":
                print("  También puedes usar scripts/setup-linux.sh --install-motrix")
    elif not motrix_ready:
        suggestions += 1
        print("  Abre Motrix una vez y revisa engine.rpcSecret en su settings.json.")
    if suggestions == 0:
        print("  Todo listo. Siguiente paso: python3 rebuild.py init (o py -3 en Windows)")
    return 0


def init_library(args: argparse.Namespace) -> int:
    library = resolve_path(args.library)
    for name in ["Inbox", "Corruptos", "Duplicados"]:
        (library / name).mkdir(parents=True, exist_ok=True)
    episodes, by_code, set1_by_part = load_episodes()
    for season in sorted({ep.season for ep in episodes}):
        (library / f"Season {season:02d}").mkdir(parents=True, exist_ok=True)
    write_state(library, episodes, by_code, set1_by_part)
    print(f"Biblioteca inicializada en {library}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--library", default=str(DEFAULT_LIBRARY), help="Raíz de la biblioteca")
    parser.add_argument("--mkvmerge", default=None, help="Ruta a mkvmerge")
    parser.add_argument("--mkvpropedit", default=None, help="Ruta a mkvpropedit")
    parser.add_argument("--player", default=None, help="Ruta a VLC/mpv")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("organize", help="Organiza videos nuevos")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--inbox", default=None)
    p.add_argument("--no-size", action="store_true", help="No comprobar tamaño esperado")
    p.add_argument("--no-structure", action="store_true", help="No verificar estructura Matroska")
    p.add_argument("--min-size-mb", type=float, default=50.0)
    p.set_defaults(func=organize)

    p = sub.add_parser("verify", help="Verifica la biblioteca")
    p.add_argument("--quarantine", action="store_true", help="Mueve los problemáticos a Corruptos")
    p.add_argument("--no-structure", action="store_true")
    p.set_defaults(func=verify)

    p = sub.add_parser("play", help="Reproduce con VLC/mpv")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=play)

    p = sub.add_parser("motrix-add", help="Añade una URL directa a Motrix")
    p.add_argument("urls", nargs="+")
    p.add_argument("--name", default=None)
    p.add_argument("--dir", default=None)
    p.add_argument("--user-agent", default=None)
    p.add_argument("--referer", default=None)
    p.add_argument("--port", type=int, default=None)
    p.add_argument("--secret", default=None)
    p.add_argument("--settings", default=None, help="Ruta a settings.json de Motrix")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=motrix_add)

    p = sub.add_parser("doctor", help="Comprueba dependencias")
    p.set_defaults(func=doctor)

    p = sub.add_parser("init", help="Crea la estructura de biblioteca")
    p.set_defaults(func=init_library)

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except ToolkitError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Cancelado.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
