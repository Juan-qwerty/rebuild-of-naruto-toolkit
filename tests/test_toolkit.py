from __future__ import annotations

import argparse
import contextlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import rebuild  # noqa: E402


def dummy_video(path: Path, size: int = 1024 * 1024) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"0" * size)
    return path


def organize_args(library: Path, **overrides) -> argparse.Namespace:
    values = {
        "library": str(library),
        "mkvmerge": None,
        "mkvpropedit": None,
        "dry_run": False,
        "inbox": None,
        "no_size": True,
        "no_structure": True,
        "min_size_mb": 0.0,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def motrix_args(library: Path, settings: Path, **overrides) -> argparse.Namespace:
    values = {
        "library": str(library),
        "settings": str(settings),
        "urls": ["https://example.com/episode.mkv"],
        "name": None,
        "dir": None,
        "user_agent": None,
        "referer": None,
        "port": None,
        "secret": None,
        "dry_run": True,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


class DataTests(unittest.TestCase):
    def test_data_counts(self):
        episodes, by_code, set1 = rebuild.load_episodes()
        self.assertEqual(len(episodes), 74)
        self.assertEqual(len(set1), 17)
        self.assertEqual(len(by_code), 74)
        self.assertEqual([ep.code for ep in episodes][:3], ["S01E01", "S01E02", "S01E03"])
        self.assertEqual(
            {ep.source_part for ep in episodes if ep.source_part},
            {
                "1a", "2a", "3a", "3b", "4a", "5a", "5b", "5c", "5d", "5e", "5f",
                "6a", "6b", "7a", "7b", "7c", "7d",
            },
        )

    def test_data_is_sorted_and_unique(self):
        episodes, _, _ = rebuild.load_episodes()
        keys = [(ep.season, ep.episode) for ep in episodes]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len({ep.code for ep in episodes}), len(episodes))
        self.assertEqual(len(keys), len(set(keys)))

    def test_set1_metadata(self):
        episodes, _, _ = rebuild.load_episodes()
        set1 = [ep for ep in episodes if ep.source_part]
        self.assertEqual(len(set1), 17)
        for ep in set1:
            self.assertIsNotNone(ep.expected_gb)
            self.assertGreater(ep.expected_gb or 0, 0)
            self.assertTrue(ep.source_name.endswith(".mkv"))
            self.assertTrue(ep.arc_name.startswith("Arc "))

    def test_set3_expected_sizes(self):
        _, by_code, _ = rebuild.load_episodes()
        self.assertEqual(
            {code: by_code[code].expected_gb for code in ("S03E01", "S03E02", "S03E03")},
            {"S03E01": 8.7, "S03E02": 12.2, "S03E03": 5.5},
        )

    def test_set4_expected_sizes(self):
        _, by_code, _ = rebuild.load_episodes()
        s04 = {code: ep.expected_gb for code, ep in by_code.items() if code.startswith("S04")}
        self.assertEqual(len(s04), 23)
        self.assertTrue(all(value is not None and value > 0 for value in s04.values()))
        self.assertEqual(
            {
                code: by_code[code].expected_gb
                for code in ("S04E01", "S04E08", "S04E22", "S04E23")
            },
            {"S04E01": 9.8, "S04E08": 7.0, "S04E22": 19.1, "S04E23": 10.7},
        )

    def test_subtitles_exist(self):
        episodes, _, _ = rebuild.load_episodes()
        missing = [ep.code for ep in episodes if not ep.subtitle_path.is_file()]
        self.assertEqual(missing, [])
        self.assertEqual(len(list((ROOT / "subtitles").rglob("*.spa.srt"))), 74)
        for ep in episodes:
            self.assertIn(f" - {ep.code} - ", ep.subtitle)


class MatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.episodes, cls.by_code, cls.set1 = rebuild.load_episodes()

    def match(self, name):
        return rebuild.match_episode(name, self.episodes, self.by_code, self.set1)

    def test_set1_parts(self):
        for name, code, base in [
            ("Naruto 1a - Academy Days [4.3] (1080p).mkv", "S01E01", "Naruto 1a - Academy Days [4.3] (1080p)"),
            ("Naruto 3b - The Bridge [4.3] (1080p).mkv", "S01E04", "Naruto 3b - The Bridge [4.3] (1080p)"),
            ("Naruto 6b - The Offer [4.3] (1080p).mkv", "S01E13", "Naruto 6b - The Offer [4.3] (1080p)"),
            ("Naruto 7d - Broken Bond [4.3] (1080p).mkv", "S01E17", "Naruto 7d - Broken Bond [4.3] (1080p)"),
        ]:
            result = self.match(name)
            self.assertIsNotNone(result)
            self.assertEqual(result.episode.code, code)
            self.assertEqual(result.episode.target_base, base)

    def test_sxxeyy(self):
        result = self.match("Rebuild of Naruto - S01E04 - The Bridge.mkv")
        self.assertIsNotNone(result)
        self.assertEqual(result.episode.code, "S01E04")
        self.assertEqual(result.episode.target_base, "Naruto 3b - The Bridge [4.3] (1080p)")

    def test_nxeyy(self):
        result = self.match("Rebuild of Naruto 1x02.mkv")
        self.assertIsNotNone(result)
        self.assertEqual(result.episode.code, "S01E02")

    def test_title(self):
        result = self.match("Naruto - The Bell Test [1080p].mkv")
        self.assertIsNotNone(result)
        self.assertEqual(result.episode.code, "S01E02")

    def test_set1_title_mismatch_warns(self):
        result = self.match("Naruto 6b - Wrong Title [4.3] (1080p).mkv")
        self.assertIsNotNone(result)
        self.assertEqual(result.episode.code, "S01E13")
        self.assertTrue(result.warnings)

    def test_set3_kakashi_gaiden_parts(self):
        for name, code, base in [
            (
                "Kakashi Gaiden 1a - Obito Uchiha [16.9] (1080p).mkv",
                "S03E01",
                "Rebuild of Naruto - S03E01 - Obito Uchiha",
            ),
            (
                "Kakashi Gaiden 2a - ANBU Days [16.9] (1080p).mkv",
                "S03E02",
                "Rebuild of Naruto - S03E02 - Kakashi ANBU Days",
            ),
            (
                "Kakashi Gaiden 3a - Team 7 [16.9] (1080p).mkv",
                "S03E03",
                "Rebuild of Naruto - S03E03 - Kakashi Team 7",
            ),
        ]:
            result = self.match(name)
            self.assertIsNotNone(result)
            self.assertEqual(result.episode.code, code)
            self.assertEqual(result.episode.target_base, base)
            self.assertTrue(result.reason.startswith("Set 3:"))
            self.assertEqual(result.warnings, [])

    def test_set3_title_mismatch_warns(self):
        result = self.match("Kakashi Gaiden 2a - Team 7 [16.9] (1080p).mkv")
        self.assertIsNotNone(result)
        self.assertEqual(result.episode.code, "S03E02")
        self.assertTrue(result.warnings)

    def test_kakashi_short_title_alias(self):
        result = self.match("ANBU Days [1080p].mkv")
        self.assertIsNotNone(result)
        self.assertEqual(result.episode.code, "S03E02")

    def test_set4_shippuden_parts(self):
        for name, code, base in [
            (
                "Naruto Shippuden 1a - The First Exam [16.9] (1080p).mkv",
                "S04E01",
                "Rebuild of Naruto - S04E01 - The First Test",
            ),
            (
                "Naruto Shippuden 1b - The Second Exam [16.9] (1080p).mkv",
                "S04E02",
                "Rebuild of Naruto - S04E02 - The Second Test",
            ),
            (
                "Naruto Shippuden 2c - The Puppet Master [4.3] (1080p).mkv",
                "S04E06",
                "Rebuild of Naruto - S04E06 - The Puppet Master",
            ),
            (
                "Naruto Shippuden 3b - The Secret Mission [4.3] (1080p).mkv",
                "S04E08",
                "Rebuild of Naruto - S04E08 - The Secret Mission",
            ),
            (
                "Naruto Shippuden 9c - Know Pain [16.9] (1080p).mkv",
                "S04E23",
                "Rebuild of Naruto - S04E23 - Know Pain",
            ),
        ]:
            result = self.match(name)
            self.assertIsNotNone(result)
            self.assertEqual(result.episode.code, code)
            self.assertEqual(result.episode.target_base, base)
            self.assertTrue(result.reason.startswith("Set 4:"))
            self.assertEqual(result.warnings, [])

    def test_set4_title_mismatch_warns(self):
        result = self.match("Naruto Shippuden 2a - King [4.3] (1080p).mkv")
        self.assertIsNotNone(result)
        self.assertEqual(result.episode.code, "S04E04")
        self.assertTrue(result.warnings)

    def test_set4_exam_alias_without_prefix(self):
        result = self.match("The First Exam [1080p].mkv")
        self.assertIsNotNone(result)
        self.assertEqual(result.episode.code, "S04E01")

    def test_unknown(self):
        self.assertIsNone(self.match("otro video cualquiera.mkv"))


class SizeTests(unittest.TestCase):
    def test_size_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.mkv"
            path.write_bytes(b"0" * (1024 * 1024))
            ep = rebuild.Episode(1, 1, "S01E01", "Academy Days", "1a", 0.001, "x")
            self.assertTrue(rebuild.check_size(ep, path).ok)

    def test_size_low(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.mkv"
            path.write_bytes(b"0" * (1024 * 1024))
            ep = rebuild.Episode(1, 1, "S01E01", "Academy Days", "1a", 0.05, "x")
            self.assertFalse(rebuild.check_size(ep, path).ok)


class PartialDownloadTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(rebuild, "motrix_active_paths", return_value=set())
        self.addCleanup(patcher.stop)
        patcher.start()

    def test_partial_markers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("a.mkv.aria2", "b.mkv.crdownload", "c.mkv.part", "d.mkv.partial"):
                self.assertTrue(rebuild.is_partial_download(root / name), name)
            self.assertFalse(rebuild.is_partial_download(root / "complete.mkv"))

    def test_video_with_aria2_sidecar_is_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = dummy_video(root / "Naruto 7a - Rift [4.3] (1080p).mkv")
            sidecar = video.with_name(video.name + ".aria2")
            sidecar.write_bytes(b"")
            self.assertTrue(rebuild.is_partial_download(video))
            self.assertIn(video, rebuild.find_partial_downloads([root]))
            self.assertEqual(rebuild.collect_videos(root, [root]), [])

    def test_partial_download_is_not_organized(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            inbox = library / "Inbox"
            inbox.mkdir()
            video = dummy_video(inbox / "Naruto 7a - Rift [4.3] (1080p).mkv")
            video.with_name(video.name + ".aria2").write_bytes(b"")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = rebuild.organize(organize_args(library))
            self.assertEqual(result, 0)
            self.assertIn("descarga parcial ignorada", output.getvalue().lower())
            self.assertTrue(video.exists())
            self.assertFalse(list((library / "Corruptos").glob("*.mkv")))
            self.assertFalse((library / "Season 01" / video.name).exists())


class OrganizeTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(rebuild, "motrix_active_paths", return_value=set())
        self.addCleanup(patcher.stop)
        patcher.start()

    def test_dry_run_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            inbox = library / "Inbox"
            video = dummy_video(inbox / "Naruto 7a - Rift [4.3] (1080p).mkv")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = rebuild.organize(organize_args(library, dry_run=True))
            self.assertEqual(result, 0)
            text = output.getvalue()
            self.assertIn("S01E14", text)
            self.assertIn("Naruto 7a - Rift", text)
            self.assertFalse((library / "Season 01" / video.name).exists())

    def test_organize_moves_and_copies_subtitle(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            inbox = library / "Inbox"
            source = dummy_video(inbox / "Naruto 7a - Rift [4.3] (1080p).mkv")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = rebuild.organize(organize_args(library))
            self.assertEqual(result, 0)
            target = library / "Season 01" / source.name
            self.assertTrue(target.is_file())
            self.assertTrue(target.with_suffix(".spa.srt").is_file())
            order = (library / "ORDEN DE CAPITULOS.txt").read_text(encoding="utf-8")
            self.assertIn("[x] 7a - Rift", order)
            self.assertIn("[ ] 1a - Academy Days", order)
            self.assertIn("<-- SIGUIENTE", order)

    def test_organize_without_mkvmerge_leaves_file_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            inbox = library / "Inbox"
            video = dummy_video(inbox / "Naruto 7a - Rift [4.3] (1080p).mkv")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = rebuild.organize(
                    organize_args(
                        library,
                        no_structure=False,
                        mkvmerge=str(library / "missing-mkvmerge"),
                    )
                )
            self.assertEqual(result, 1)
            self.assertTrue(video.exists())
            self.assertFalse((library / "Corruptos").exists())
            text = output.getvalue()
            self.assertIn("No verificado", text)
            self.assertIn("no verificados", text)
            self.assertFalse((library / "Season 01" / video.name).exists())

    def test_organize_duplicate_goes_to_duplicados(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            inbox = library / "Inbox"
            name = "Naruto 7a - Rift [4.3] (1080p).mkv"
            dummy_video(inbox / name)
            with contextlib.redirect_stdout(io.StringIO()):
                rebuild.organize(organize_args(library))
            dummy_video(inbox / name)
            with contextlib.redirect_stdout(io.StringIO()):
                result = rebuild.organize(organize_args(library))
            self.assertEqual(result, 0)
            self.assertTrue((library / "Duplicados" / name).is_file())
            self.assertFalse((inbox / name).exists())

    def test_organize_set3_gaiden_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            inbox = library / "Inbox"
            dummy_video(inbox / "Kakashi Gaiden 2a - ANBU Days [16.9] (1080p).mkv")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = rebuild.organize(organize_args(library))
            self.assertEqual(result, 0)
            target = (
                library
                / "Season 03"
                / "Rebuild of Naruto - S03E02 - Kakashi ANBU Days.mkv"
            )
            self.assertTrue(target.is_file())
            self.assertTrue(target.with_name(target.stem + ".spa.srt").is_file())
            self.assertIn("S03E02", output.getvalue())

    def test_organize_set4_shippuden_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            inbox = library / "Inbox"
            dummy_video(inbox / "Naruto Shippuden 1a - The First Exam [16.9] (1080p).mkv")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = rebuild.organize(organize_args(library))
            self.assertEqual(result, 0)
            target = (
                library
                / "Season 04"
                / "Rebuild of Naruto - S04E01 - The First Test.mkv"
            )
            self.assertTrue(target.is_file())
            self.assertTrue(target.with_name(target.stem + ".spa.srt").is_file())
            self.assertIn("S04E01", output.getvalue())

    def test_organize_skips_active_motrix_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            inbox = library / "Inbox"
            video = dummy_video(inbox / "Naruto 7a - Rift [4.3] (1080p).mkv")
            active = {os.path.normcase(str(video.resolve()))}
            output = io.StringIO()
            with mock.patch.object(rebuild, "motrix_active_paths", return_value=active):
                with contextlib.redirect_stdout(output):
                    result = rebuild.organize(organize_args(library))
            self.assertEqual(result, 0)
            self.assertIn("descarga activa en Motrix", output.getvalue())
            self.assertTrue(video.exists())
            self.assertFalse((library / "Season 01" / video.name).exists())
            self.assertFalse((library / "Corruptos").exists())


class StateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.episodes, cls.by_code, cls.set1 = rebuild.load_episodes()

    def test_write_state_initial(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            rebuild.write_state(library, self.episodes, self.by_code, self.set1)
            order = (library / "ORDEN DE CAPITULOS.txt").read_text(encoding="utf-8")
            self.assertIn("[ ] 1a - Academy Days", order)
            self.assertIn("SIGUIENTE", order)
            self.assertTrue((library / "Mapa de episodios.csv").is_file())
            self.assertTrue((library / "Mapa de origen - Set 1.csv").is_file())
            self.assertTrue((library / "Ver en orden.m3u").is_file())
            source = (library / "Mapa de origen - Set 1.csv").read_text(encoding="utf-8-sig")
            self.assertIn("Arco;Archivo de origen", source)
            self.assertIn("Arc 1 - Childhood", source)

    def test_write_state_detects_generic_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            # The generic Rebuild name is not the Set 1 target name, but it is a
            # valid library file and must still count as downloaded.
            video = dummy_video(
                library / "Season 01" / "Rebuild of Naruto - S01E01 - Academy Days.mkv"
            )
            rebuild.write_state(library, self.episodes, self.by_code, self.set1)
            order = (library / "ORDEN DE CAPITULOS.txt").read_text(encoding="utf-8")
            self.assertIn("[x] 1a - Academy Days", order)
            self.assertNotIn("mismo nombre que la página", order)
            self.assertIn("Archivo en biblioteca", order)
            contents = (library / "Mapa de episodios.csv").read_text(encoding="utf-8-sig")
            self.assertIn("S01E01;Academy Days", contents)
            self.assertIn("Rebuild of Naruto - S01E01 - Academy Days.mkv", contents)
            playlist = (library / "Ver en orden.m3u").read_text(encoding="utf-8")
            self.assertIn(video.name, playlist)

    def test_write_state_clears_removed_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            video = dummy_video(library / "Season 01" / "Naruto 1a - Academy Days [4.3] (1080p).mkv")
            rebuild.write_state(library, self.episodes, self.by_code, self.set1)
            video.unlink()
            rebuild.write_state(library, self.episodes, self.by_code, self.set1)
            order = (library / "ORDEN DE CAPITULOS.txt").read_text(encoding="utf-8")
            self.assertIn("[ ] 1a - Academy Days", order)
            self.assertIn("<-- SIGUIENTE", order)
            playlist = (library / "Ver en orden.m3u").read_text(encoding="utf-8")
            self.assertEqual(playlist, "#EXTM3U\n")

    def test_playlist_is_in_episode_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            dummy_video(library / "Season 01" / "Zzz S01E02 - The Bell Test.mkv")
            dummy_video(library / "Season 01" / "Aaa S01E01 - Academy Days.mkv")
            dummy_video(library / "Season 04" / "Mmm S04E01 - The First Test.mkv")
            videos = rebuild.playlist_videos(library, self.episodes, self.by_code, self.set1)
            self.assertEqual([video.name for video in videos[:3]], [
                "Aaa S01E01 - Academy Days.mkv",
                "Zzz S01E02 - The Bell Test.mkv",
                "Mmm S04E01 - The First Test.mkv",
            ])

    def test_m3u_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            dummy_video(library / "Season 01" / "Naruto 2a - The Bell Test [4.3] (1080p).mkv")
            dummy_video(library / "Season 01" / "Naruto 1a - Academy Days [4.3] (1080p).mkv")
            rebuild.write_state(library, self.episodes, self.by_code, self.set1)
            playlist = (library / "Ver en orden.m3u").read_text(encoding="utf-8")
            self.assertLess(playlist.index("S01E01"), playlist.index("S01E02"))


class VerifyTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(rebuild, "motrix_active_paths", return_value=set())
        self.addCleanup(patcher.stop)
        patcher.start()

    def verify_args(self, library: Path, **overrides) -> argparse.Namespace:
        values = {
            "library": str(library),
            "mkvmerge": None,
            "quarantine": False,
            "no_structure": True,
        }
        values.update(overrides)
        return argparse.Namespace(**values)

    def test_verify_ok_and_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            video = dummy_video(
                library / "Season 05" / "Rebuild of Naruto - S05E01 - The Five Kage.mkv"
            )
            video.with_name(video.stem + ".spa.srt").write_text("1\n", encoding="utf-8")
            output = io.StringIO()
            with mock.patch.object(
                rebuild, "check_structure", return_value=rebuild.Check(True, "estructura OK")
            ):
                with contextlib.redirect_stdout(output):
                    result = rebuild.verify(self.verify_args(library, no_structure=False))
            self.assertEqual(result, 0)
            self.assertIn("OK", output.getvalue())
            contents = (library / "Mapa de episodios.csv").read_text(encoding="utf-8-sig")
            self.assertIn("S05E01;The Five Kage", contents)
            self.assertIn("Sí", contents)
            playlist = (library / "Ver en orden.m3u").read_text(encoding="utf-8")
            self.assertIn("S05E01 - The Five Kage", playlist)

    def test_verify_without_mkvmerge_is_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            video = dummy_video(
                library / "Season 05" / "Rebuild of Naruto - S05E01 - The Five Kage.mkv"
            )
            video.with_name(video.stem + ".spa.srt").write_text("1\n", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = rebuild.verify(
                    self.verify_args(
                        library,
                        no_structure=False,
                        mkvmerge=str(library / "missing-mkvmerge"),
                    )
                )
            self.assertEqual(result, 1)
            text = output.getvalue()
            self.assertIn("No verificado", text)
            self.assertIn("no verificados 1", text)

    def test_verify_no_structure_is_explicit_omission(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            video = dummy_video(
                library / "Season 05" / "Rebuild of Naruto - S05E01 - The Five Kage.mkv"
            )
            video.with_name(video.stem + ".spa.srt").write_text("1\n", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = rebuild.verify(self.verify_args(library, no_structure=True))
            self.assertEqual(result, 0)
            text = output.getvalue()
            self.assertIn("Omitida", text)
            self.assertIn("omitidas 1", text)

    def test_verify_warns_about_pending_inbox_videos(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            video = dummy_video(
                library / "Inbox" / "Rebuild of Naruto - S05E01 - The Five Kage.mkv"
            )
            video.with_name(video.stem + ".spa.srt").write_text("1\n", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = rebuild.verify(self.verify_args(library))
            self.assertEqual(result, 0)
            self.assertIn("videos pendientes en Inbox", output.getvalue())
            self.assertFalse((library / "Season 05").exists())

    def test_verify_unknown_file_fails_and_keeps_state_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            dummy_video(library / "Season 05" / "otro video.mkv")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = rebuild.verify(self.verify_args(library))
            self.assertEqual(result, 1)
            self.assertIn("no identificado", output.getvalue())
            playlist = (library / "Ver en orden.m3u").read_text(encoding="utf-8")
            self.assertEqual(playlist, "#EXTM3U\n")

    def test_verify_quarantine_moves_duplicate_to_duplicados(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            canonical = dummy_video(
                library / "Season 05" / "Rebuild of Naruto - S05E01 - The Five Kage.mkv"
            )
            canonical.with_name(canonical.stem + ".spa.srt").write_text("1\n", encoding="utf-8")
            duplicate = dummy_video(
                library / "Season 05" / "Zzz S05E01 - The Five Kage.mkv"
            )
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = rebuild.verify(self.verify_args(library, quarantine=True))
            self.assertEqual(result, 1)
            self.assertTrue((library / "Duplicados" / duplicate.name).is_file())
            self.assertFalse(duplicate.exists())
            self.assertTrue(canonical.exists())

    def test_verify_missing_subtitle_is_not_quarantined(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            video = dummy_video(
                library / "Season 05" / "Rebuild of Naruto - S05E02 - Shinobi of Darkness.mkv"
            )
            with contextlib.redirect_stdout(io.StringIO()):
                result = rebuild.verify(self.verify_args(library, quarantine=True))
            self.assertEqual(result, 1)
            self.assertTrue(video.exists())
            self.assertFalse((library / "Corruptos").exists())
            # organize can restore the missing subtitle without touching the video.
            with contextlib.redirect_stdout(io.StringIO()):
                rebuild.organize(organize_args(library))
            self.assertTrue(video.with_name(video.stem + ".spa.srt").is_file())


class PlayTests(unittest.TestCase):
    def test_explicit_vlc_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            player = Path(tmp) / ("vlc.exe" if os.name == "nt" else "vlc")
            player.write_bytes(b"")
            found, kind = rebuild.find_player(str(player))
            self.assertEqual(found, str(player))
            self.assertEqual(kind, "vlc")

    def test_player_commands(self):
        video = Path("Season 01") / "episode.mkv"
        vlc = rebuild.build_player_command("vlc", "vlc", [video])
        self.assertIn("--audio-language=jpn,ja", vlc)
        self.assertIn("--sub-language=spa,es", vlc)
        self.assertEqual(vlc[-1], str(video))
        mpv = rebuild.build_player_command("mpv", "mpv", [video])
        self.assertIn("--alang=ja,jpn", mpv)
        self.assertIn("--slang=es,spa", mpv)
        custom = rebuild.build_player_command("custom-player", "custom", [video])
        self.assertEqual(custom, ["custom-player", str(video)])

    def test_play_dry_run_keeps_episode_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            dummy_video(library / "Season 01" / "Zzz S01E02 - The Bell Test.mkv")
            dummy_video(library / "Season 01" / "Aaa S01E01 - Academy Days.mkv")
            player = Path(tmp) / ("vlc.exe" if os.name == "nt" else "vlc")
            player.write_bytes(b"")
            args = argparse.Namespace(library=str(library), player=str(player), dry_run=True)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = rebuild.play(args)
            self.assertEqual(result, 0)
            text = output.getvalue()
            self.assertLess(text.index("Aaa S01E01"), text.index("Zzz S01E02"))

    def test_play_dry_run_without_player_is_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            dummy_video(library / "Season 01" / "Aaa S01E01 - Academy Days.mkv")
            dummy_video(library / "Season 01" / "Zzz S01E02 - The Bell Test.mkv")
            args = argparse.Namespace(library=str(library), player=None, dry_run=True)
            output = io.StringIO()
            with mock.patch.object(rebuild, "find_player", return_value=(None, "")):
                with contextlib.redirect_stdout(output):
                    result = rebuild.play(args)
            self.assertEqual(result, 0)
            text = output.getvalue()
            self.assertIn("Orden:", text)
            self.assertIn("Comando:", text)
            self.assertIn("Aaa S01E01", text)
            self.assertIn("Zzz S01E02", text)
            self.assertLess(text.index("Aaa S01E01"), text.index("Zzz S01E02"))


class MotrixTests(unittest.TestCase):
    def test_payload(self):
        payload = rebuild.build_rpc_payload(
            "secret", "aria2.addUri", [["https://example.com/x.mkv"], {"out": "x.mkv"}]
        )
        self.assertEqual(payload["jsonrpc"], "2.0")
        self.assertEqual(payload["method"], "aria2.addUri")
        self.assertEqual(payload["params"][0], "token:secret")
        self.assertEqual(payload["params"][1], ["https://example.com/x.mkv"])
        self.assertEqual(payload["params"][2]["out"], "x.mkv")

    def test_sync_detection(self):
        self.assertTrue(rebuild.is_sync_url("https://m109.syncusercontent1.com/file.mkv"))
        self.assertTrue(rebuild.is_sync_url("https://sync.com/folder"))
        self.assertTrue(rebuild.is_sync_url("https://www.sync.com/folder"))
        self.assertFalse(rebuild.is_sync_url("https://example.com/file.mkv"))

    def test_rpc_call_sends_expected_json(self):
        received = {}

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["Content-Length"])
                received["body"] = json.loads(self.rfile.read(length))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(
                    b'{"jsonrpc":"2.0","id":"toolkit","result":"gid-1"}'
                )

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            response = rebuild.rpc_call(
                server.server_port,
                "secret",
                "aria2.addUri",
                [["https://example.com/x.mkv"], {"out": "x.mkv"}],
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
        self.assertEqual(response["result"], "gid-1")
        self.assertEqual(received["body"]["method"], "aria2.addUri")
        self.assertEqual(received["body"]["params"][0], "token:secret")
        self.assertEqual(received["body"]["params"][2]["out"], "x.mkv")

    def test_settings_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            with mock.patch.dict(os.environ, {"MOTRIX_SETTINGS": str(settings)}):
                self.assertEqual(rebuild.motrix_settings_path(), settings)
                self.assertEqual(rebuild.motrix_settings_path(str(settings)), settings)

    def test_active_motrix_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            settings.write_text(
                json.dumps({"engine": {"rpcPort": 16800, "rpcSecret": "secret"}}),
                encoding="utf-8",
            )
            video = dummy_video(Path(tmp) / "active.mkv")
            fake = {"result": [{"files": [{"path": str(video)}], "status": "active"}]}
            with mock.patch.object(rebuild, "motrix_settings_path", return_value=settings):
                with mock.patch.object(rebuild, "rpc_call", return_value=fake) as rpc:
                    active = rebuild.motrix_active_paths()
            self.assertIn(os.path.normcase(str(video.resolve())), active)
            rpc.assert_called_once()
            self.assertEqual(rpc.call_args.args[2], "aria2.tellActive")

    def test_active_motrix_paths_ignores_rpc_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            settings.write_text(
                json.dumps({"engine": {"rpcPort": 16800, "rpcSecret": "secret"}}),
                encoding="utf-8",
            )
            with mock.patch.object(rebuild, "motrix_settings_path", return_value=settings):
                with mock.patch.object(
                    rebuild, "rpc_call", side_effect=rebuild.ToolkitError("sin Motrix")
                ):
                    self.assertEqual(rebuild.motrix_active_paths(), set())

    def test_dry_run_without_settings_uses_explicit_port_and_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            settings = library / "missing-settings.json"
            args = motrix_args(
                library,
                settings,
                port=16800,
                secret="super-secret",
                urls=["https://example.com/episode.mkv"],
            )
            output = io.StringIO()
            with mock.patch.dict(os.environ, {"MOTRIX_SETTINGS": str(settings)}):
                with contextlib.redirect_stdout(output):
                    result = rebuild.motrix_add(args)
            self.assertEqual(result, 0)
            text = output.getvalue()
            self.assertIn("[dry-run] payload:", text)
            self.assertIn("token:***", text)
            self.assertNotIn("super-secret", text)
            self.assertFalse((library / "Inbox").exists())

    def test_dry_run_without_settings_needs_port_and_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            settings = library / "missing-settings.json"
            args = motrix_args(library, settings)
            with mock.patch.dict(os.environ, {"MOTRIX_SETTINGS": str(settings)}):
                with self.assertRaises(rebuild.ToolkitError):
                    rebuild.motrix_add(args)

    def test_name_with_multiple_urls_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            settings = library / "settings.json"
            args = motrix_args(
                library,
                settings,
                name="episode.mkv",
                urls=["https://example.com/a.mkv", "https://example.com/b.mkv"],
            )
            with self.assertRaises(rebuild.ToolkitError):
                rebuild.motrix_add(args)

    def test_invalid_url_does_not_create_inbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            settings = library / "missing-settings.json"
            args = motrix_args(library, settings, urls=["file:///etc/passwd"])
            with mock.patch.dict(os.environ, {"MOTRIX_SETTINGS": str(settings)}):
                with self.assertRaises(rebuild.ToolkitError):
                    rebuild.motrix_add(args)
            self.assertFalse((library / "Inbox").exists())

    def test_dry_run_warns_for_sync_without_user_agent(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            settings = library / "settings.json"
            settings.write_text(
                json.dumps({"engine": {"rpcPort": 16800, "rpcSecret": "test"}}),
                encoding="utf-8",
            )
            args = motrix_args(
                library,
                settings,
                urls=["https://m109.syncusercontent1.com/path/episode.mkv"],
            )
            output = io.StringIO()
            with mock.patch.dict(os.environ, {"MOTRIX_SETTINGS": str(settings)}):
                with contextlib.redirect_stdout(output):
                    result = rebuild.motrix_add(args)
            self.assertEqual(result, 0)
            text = output.getvalue()
            self.assertIn("User-Agent", text)
            self.assertIn("episode.mkv", text)
            self.assertFalse((library / "Inbox").exists())

    def test_dry_run_does_not_warn_when_user_agent_is_given(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            settings = library / "settings.json"
            settings.write_text(
                json.dumps({"engine": {"rpcPort": 16800, "rpcSecret": "test"}}),
                encoding="utf-8",
            )
            args = motrix_args(
                library,
                settings,
                urls=["https://m109.syncusercontent1.com/path/episode.mkv"],
                user_agent="Mozilla/5.0",
            )
            output = io.StringIO()
            with mock.patch.dict(os.environ, {"MOTRIX_SETTINGS": str(settings)}):
                with contextlib.redirect_stdout(output):
                    rebuild.motrix_add(args)
            self.assertNotIn("Aviso: los enlaces de Sync", output.getvalue())

    def test_rejects_non_http_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            settings = library / "settings.json"
            settings.write_text(
                json.dumps({"engine": {"rpcPort": 16800, "rpcSecret": "test"}}),
                encoding="utf-8",
            )
            args = motrix_args(library, settings, urls=["file:///etc/passwd"])
            with self.assertRaises(rebuild.ToolkitError):
                rebuild.motrix_add(args)

    def test_rejects_invalid_settings_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            settings = library / "settings.json"
            settings.write_text("[]", encoding="utf-8")
            args = motrix_args(library, settings)
            with self.assertRaises(rebuild.ToolkitError):
                rebuild.motrix_add(args)


class ParserTests(unittest.TestCase):
    def test_documented_top_level_options(self):
        parser = rebuild.build_parser()
        args = parser.parse_args(["--player", "vlc", "play", "--dry-run"])
        self.assertEqual(args.command, "play")
        self.assertEqual(args.player, "vlc")
        self.assertTrue(args.dry_run)
        args = parser.parse_args(["--library", "lib", "organize", "--inbox", "inbox"])
        self.assertEqual(args.command, "organize")
        self.assertEqual(args.library, "lib")
        self.assertEqual(args.inbox, "inbox")
        args = parser.parse_args(
            ["--mkvmerge", "mkvmerge", "--mkvpropedit", "mkvpropedit", "organize"]
        )
        self.assertEqual(args.mkvmerge, "mkvmerge")
        self.assertEqual(args.mkvpropedit, "mkvpropedit")


class DoctorTests(unittest.TestCase):
    def test_doctor_does_not_fail_without_optional_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = argparse.Namespace(
                library=tmp,
                mkvmerge=str(Path(tmp) / "missing-mkvmerge"),
                mkvpropedit=str(Path(tmp) / "missing-mkvpropedit"),
                player=str(Path(tmp) / "missing-player"),
            )
            output = io.StringIO()
            with mock.patch.dict(
                os.environ, {"MOTRIX_SETTINGS": str(Path(tmp) / "missing-settings.json")}
            ):
                with contextlib.redirect_stdout(output):
                    result = rebuild.doctor(args)
            self.assertEqual(result, 0)
            text = output.getvalue()
            self.assertIn("Episodios en datos: 74/74", text)
            self.assertIn("Subtítulos: 74/74 (OK)", text)
            self.assertIn("Sugerencias", text)
            self.assertIn("FALTA", text)

    def test_doctor_warns_if_subtitles_are_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            subtitle_dir = Path(tmp) / "subtitles"
            (subtitle_dir / "Season 01").mkdir(parents=True)
            (subtitle_dir / "Season 01" / "one.spa.srt").write_text("1\n", encoding="utf-8")
            args = argparse.Namespace(
                library=tmp,
                mkvmerge=None,
                mkvpropedit=None,
                player=None,
            )
            output = io.StringIO()
            with mock.patch.object(rebuild, "SUBTITLE_DIR", subtitle_dir):
                with mock.patch.dict(
                    os.environ,
                    {"MOTRIX_SETTINGS": str(Path(tmp) / "missing-settings.json")},
                ):
                    with contextlib.redirect_stdout(output):
                        result = rebuild.doctor(args)
            self.assertEqual(result, 0)
            text = output.getvalue()
            self.assertIn("Subtítulos: 1/74", text)
            self.assertIn("FALTAN 73", text)

    def test_doctor_reports_invalid_motrix_settings_without_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            settings.write_text("[]", encoding="utf-8")
            args = argparse.Namespace(
                library=tmp,
                mkvmerge=None,
                mkvpropedit=None,
                player=None,
            )
            output = io.StringIO()
            with mock.patch.dict(os.environ, {"MOTRIX_SETTINGS": str(settings)}):
                with contextlib.redirect_stdout(output):
                    result = rebuild.doctor(args)
            self.assertEqual(result, 0)
            self.assertIn("ERROR", output.getvalue())


class StructureTests(unittest.TestCase):
    def test_invalid_mkv(self):
        mkvmerge = os.environ.get("MKVMERGE") or shutil.which("mkvmerge")
        if not mkvmerge:
            self.skipTest("mkvmerge no disponible")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.mkv"
            path.write_bytes(b"not a matroska file" * 1000)
            result = rebuild.check_structure(path, mkvmerge)
            self.assertFalse(result.ok)
            self.assertTrue(result.verified)

    def test_missing_mkvmerge_is_no_verificado(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.mkv"
            path.write_bytes(b"x")
            result = rebuild.check_structure(path, None)
            self.assertFalse(result.ok)
            self.assertFalse(result.verified)
            self.assertIn("no verificado", result.detail.lower())

    def test_no_temp_space_is_no_verificado(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.mkv"
            path.write_bytes(b"x" * 1024)
            with mock.patch.object(
                rebuild.shutil, "disk_usage", return_value=mock.Mock(free=0)
            ):
                result = rebuild.check_structure(path, "mkvmerge")
            self.assertFalse(result.ok)
            self.assertFalse(result.verified)
            self.assertIn("espacio", result.detail)

    def test_structure_timeout_is_no_verificado(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.mkv"
            path.write_bytes(b"x" * 1024)
            with mock.patch.object(
                rebuild,
                "run_command",
                side_effect=subprocess.TimeoutExpired(["mkvmerge"], 1),
            ):
                result = rebuild.check_structure(path, "mkvmerge")
            self.assertFalse(result.ok)
            self.assertFalse(result.verified)
            self.assertIn("tiempo", result.detail)


class ScriptTests(unittest.TestCase):
    def test_windows_setup_uses_detected_python(self):
        text = (ROOT / "scripts" / "setup-windows.ps1").read_text(encoding="utf-8")
        self.assertNotIn("& py -3", text)
        self.assertIn("$python.Exe", text)

    def test_linux_setup_mentions_package_managers_and_motrix(self):
        text = (ROOT / "scripts" / "setup-linux.sh").read_text(encoding="utf-8")
        self.assertIn("pacman", text)
        self.assertIn("apt-get", text)
        self.assertIn("dnf", text)
        self.assertIn("--install-motrix", text)
        self.assertIn(".pacman", text)

    def test_macos_setup_mentions_brew_and_motrix(self):
        text = (ROOT / "scripts" / "setup-macos.sh").read_text(encoding="utf-8")
        self.assertIn("brew install python mkvtoolnix", text)
        self.assertIn("brew install --cask motrix", text)


class ProjectHygieneTests(unittest.TestCase):
    TEXT_SUFFIXES = {
        ".md", ".py", ".ps1", ".bat", ".sh", ".csv", ".txt", ".json",
        ".yml", ".yaml", ".srt", ".gitignore", ".gitattributes",
    }
    MEDIA_SUFFIXES = {
        ".mkv", ".mp4", ".avi", ".m4v", ".mov", ".webm",
        ".aria2", ".crdownload", ".part", ".partial",
    }
    BINARY_SUFFIXES = {
        ".exe", ".dll", ".msi", ".dmg", ".pkg", ".deb", ".rpm", ".pacman",
        ".flatpak", ".spk", ".fpk", ".appimage", ".zip", ".7z", ".tar",
        ".tar.xz", ".xz", ".gz", ".pyc",
    }
    EXCLUDED_PARTS = {
        ".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache",
        ".ruff_cache", "Inbox", "Corruptos", "Duplicados", "Nuevos capitulos",
        "Rebuild of Naruto", "tools", "Herramientas",
    }

    def project_files(self):
        """Tracked files if possible; otherwise the repo minus local libraries."""
        if (ROOT / ".git").is_dir() and shutil.which("git"):
            result = subprocess.run(
                ["git", "-C", str(ROOT), "ls-files", "-z"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            if result.returncode == 0:
                names = result.stdout.decode("utf-8", errors="replace").split("\0")
                return sorted(
                    ROOT / name for name in names if name and (ROOT / name).is_file()
                )
        paths = []
        for path in ROOT.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(ROOT)
            if any(part in self.EXCLUDED_PARTS for part in relative.parts):
                continue
            if relative.parts and re.fullmatch(r"Season \d{2}", relative.parts[0]):
                continue
            paths.append(path)
        return sorted(paths)

    def text_files(self):
        for path in self.project_files():
            if path.name in {"LICENSE", ".gitignore", ".gitattributes"}:
                yield path
            elif path.suffix.lower() in self.TEXT_SUFFIXES:
                yield path

    def personal_patterns(self):
        return [
            re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s\"']+", re.IGNORECASE),
            re.compile(r"(?<![\w.])/(?:home|Users)/[A-Za-z0-9._-]+(?:/|\b)"),
            re.compile(
                r"\b(?!127\.0\.0\.1\b)(?!0\.0\.0\.0\b)(?:\d{1,3}\.){3}\d{1,3}\b"
            ),
            re.compile(r"(?i)\bSSID\s*[:=]\s*[^\s`]+"),
            re.compile(r"(?i)\b(?:Wi-?Fi|WLAN)\s+(?:name|network)\s*[:=]\s*[^\s`]+"),
            re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
            re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----"),
            re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
            re.compile(r"[?&](?:datakey|signature)=[A-Za-z0-9%._-]{8,}"),
        ]

    def test_no_media_binaries_or_large_files(self):
        for path in self.project_files():
            suffix = path.suffix.lower()
            self.assertNotIn(suffix, self.MEDIA_SUFFIXES, str(path))
            self.assertNotIn(suffix, self.BINARY_SUFFIXES, str(path))
            self.assertLess(path.stat().st_size, 2 * 1024 * 1024, str(path))

    def test_no_personal_paths_tokens_or_private_keys(self):
        patterns = self.personal_patterns()
        for path in self.text_files():
            text = path.read_text(encoding="utf-8", errors="replace")
            if path.resolve() == (ROOT / "docs" / "DEVELOPMENT.md").resolve():
                # This line is an intentional audit pattern for old history data.
                text = "\n".join(
                    line for line in text.splitlines() if "git log -p --all" not in line
                )
            for pattern in patterns:
                match = pattern.search(text)
                self.assertIsNone(match, f"{pattern.pattern} en {path}")

    def test_personal_patterns_detect_examples(self):
        patterns = self.personal_patterns()
        samples = [
            "C:" + chr(92) + "Users" + chr(92) + "demo" + chr(92) + "file.txt",
            "/" + "home" + "/demo/file.txt",
            "/" + "Users" + "/demo/file.txt",
            ".".join(["203", "0", "113", "7"]),
            "SSID" + ": ExampleNetwork",
        ]
        for sample in samples:
            self.assertTrue(
                any(pattern.search(sample) for pattern in patterns), sample
            )
        self.assertFalse(
            any(pattern.search("http://127.0.0.1:16800/jsonrpc") for pattern in patterns)
        )

    def test_untracked_inbox_mkv_does_not_break_hygiene(self):
        mkv = ROOT / "Inbox" / "hygiene-test.mkv"
        mkv.parent.mkdir(parents=True, exist_ok=True)
        mkv.write_bytes(b"not a real video")
        try:
            self.assertNotIn(mkv.resolve(), {p.resolve() for p in self.project_files()})
            self.assertNotIn(mkv, list(self.text_files()))
            # Running the hygiene checks must not fail because of an ignored MKV.
            self.test_no_media_binaries_or_large_files()
            self.test_no_personal_paths_tokens_or_private_keys()
        finally:
            mkv.unlink(missing_ok=True)

    def test_gitignore_does_not_ignore_subtitles(self):
        text = (ROOT / ".gitignore").read_text(encoding="utf-8")
        lines = text.splitlines()
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith("!"):
                continue
            self.assertNotIn("subtitles", stripped.casefold())
        for pattern in (".flatpak", ".spk", ".fpk", ".tar.xz", "/Rebuild of Naruto/"):
            self.assertIn(pattern, text)

    def test_srt_line_endings_are_normalized(self):
        attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("*.srt text eol=lf", attributes)

    def test_git_tracks_the_74_subtitles_and_no_generated_state(self):
        if not shutil.which("git"):
            self.skipTest("git no disponible")
        result = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode != 0:
            self.skipTest("no es un repositorio git")
        tracked = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        subtitles = [line for line in tracked if line.startswith("subtitles/") and line.endswith(".spa.srt")]
        self.assertEqual(len(subtitles), 74)
        for generated in (
            "ORDEN DE CAPITULOS.txt",
            "Mapa de episodios.csv",
            "Mapa de origen - Set 1.csv",
            "Ver en orden.m3u",
        ):
            self.assertNotIn(generated, tracked)

    def test_python_syntax(self):
        import py_compile

        py_compile.compile(str(ROOT / "rebuild.py"), doraise=True)


if __name__ == "__main__":
    unittest.main()
