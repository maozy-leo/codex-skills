"""Exercise the pku3b process boundary with synthetic, local-only cache files."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/pku-course-sync/scripts"
sys.path.insert(0, str(SCRIPTS))

import download_cache
import sync
import teaching
from state import State

COURSE = "示例课(26-27学年第1学期)"
CONTENT = f"{COURSE}\n• (File) 示例讲义 _1_1:_2_1"
VIDEOS = f"""> 课程回放 <
[{COURSE}]
• 课程 (上) (2026-10-09 08:00:00) aa01
• 课程 (下) (2026-10-10 08:00:00) aa02
"""
SESSION = "ua-test%40school.json"
CATALOG = "with_cache-ace"
RAW = "with_cache_bytes-abcd"
PDF = b"%PDF-1.7\nlecture\n%%EOF"


class DownloadCacheTests(unittest.TestCase):
    """Drive the real argument parser and subprocess environment without a login."""

    def setUp(self) -> None:
        """Create private cache, journal and archive roots. Returns None."""
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.cache = self.root / "cache"
        self.cache.mkdir()
        self.enterContext(patch.dict(os.environ, PKU3B_CACHE_DIR=str(self.cache)))
        self.enterContext(patch.object(teaching, "executable", side_effect=str))
        self.enterContext(patch.object(teaching.subprocess, "run", self.simulate_cli))
        self.shared = {SESSION: b"session", CATALOG: b"shared list", RAW: b"unrelated"}
        for name, content in self.shared.items():
            (self.cache / name).write_bytes(content)
        self.batch_paths: list[Path] = []
        self.recordings: dict[str, Path] = {}
        self.fail_video: str | None = None

    def simulate_cli(
        self,
        command: list[str],
        *,
        env: dict[str, str],
        **options: object,
    ) -> CompletedProcess[str]:
        """Create the two cache layers used by pku3b and fake a CLI response.

        Args:
            command: Process argv including the executable name.
            env: Child environment set by the skill.
            options: Remaining subprocess options.

        Returns:
            Local CLI result with fake file or catalog output.
        """
        folder = Path(env["PKU3B_CACHE_DIR"])
        self.assertNotEqual(folder, self.cache)
        self.assertEqual(folder.parent, self.cache)
        self.assertEqual((folder / SESSION).read_bytes(), b"session")
        self.assertEqual(os.environ["PKU3B_CACHE_DIR"], str(self.cache))
        kind, action = command[1:3]
        result = ""
        status = 0
        if action == "ls":
            self.batch_paths.append(folder)
            self.assertFalse((folder / CATALOG).exists())
            (folder / CATALOG).write_bytes(b"fresh")
            result = VIDEOS if kind == "v" else CONTENT
        elif "--help" in command:
            result = "--include-file --exclude-file"
        else:
            self.assertEqual((folder / CATALOG).read_bytes(), b"fresh")
            stage = Path(command[-1])
            (folder / RAW).write_bytes(b"new")
            if kind == "v":
                key = command[3]
                self.recordings[key] = folder
                segments = folder / "video_download" / key
                segments.mkdir(parents=True, exist_ok=True)
                (segments / "0001.ts").write_bytes(b"segment")
                (segments / "merged.ts").write_bytes(b"merged")
                (segments / "playlist.m3u8").write_bytes(b"playlist")
                status = int(self.fail_video == key)
                (stage / "raw.mp4").write_bytes(b"\0\0\0\x18ftyp" + key.encode())
            else:
                self.assertEqual(folder, self.batch_paths[-1])
                (stage / "lecture.pdf").write_bytes(PDF)
                result = "Filtered files: 0"
        return CompletedProcess(
            command,
            status,
            stdout=result,
            stderr="",
        )

    def apply_job(self, job: str) -> dict:
        """Run a synthetic download and check the shared cache afterwards.

        Args:
            job: CLI job name.

        Returns:
            Command report after cache teardown.
        """
        argv = ["sync.py", job, "--apply", "--course", "示例课"]
        if job == "homework":
            argv.extend(["--source", "content", "--id", "_1_1:_2_1", "--dir", str(self.root)])
        else:
            argv.extend(["--state-dir", str(self.root / "state"), "--root", str(self.root)])
        with patch.object(sys, "argv", argv):
            report = sync.execute(sync.arguments())
        self.assertTrue(report["batch_cache_cleaned"])
        self.assertIsNone(download_cache.ACTIVE_CACHE.get())
        self.assertFalse(self.batch_paths[-1].exists())
        for name, content in self.shared.items():
            self.assertEqual((self.cache / name).read_bytes(), content)
        return report

    def test_materials_and_homework_share_only_their_own_catalog(self) -> None:
        """Clean both types of temporary caches without deleting the PDFs."""
        self.assertEqual(self.apply_job("materials")["archived"], 1)
        self.assertEqual(self.apply_job("homework")["files"], [str(self.root / "lecture.pdf")])
        self.assertEqual(len(list(self.root.rglob("lecture.pdf"))), 2)
        self.assertEqual({path.name for path in self.cache.iterdir()}, set(self.shared))

    def test_resume_failed_video_and_clean_each_success(self) -> None:
        """Retain both segment representations only for an interrupted recording."""
        self.fail_video = "aa02"
        first = self.apply_job("videos")
        self.assertEqual(first["cache_cleaned"], 1)
        self.assertEqual(first["failed"][0]["id"], "aa02")
        self.assertFalse(self.recordings["aa01"].exists())
        pending = self.recordings["aa02"]
        self.assertEqual((pending / RAW).read_bytes(), b"new")
        self.assertTrue((pending / "video_download/aa02/0001.ts").is_file())
        self.assertFalse((pending / SESSION).exists())
        self.assertFalse((pending / CATALOG).exists())

        self.fail_video = None
        second = self.apply_job("videos")
        self.assertEqual(second["current"], 1)
        self.assertEqual(second["cache_cleaned"], 1)
        self.assertEqual(self.recordings["aa02"], pending)
        self.assertFalse(pending.exists())
        self.assertEqual(len(list(self.root.rglob("*.mp4"))), 2)

    def test_checkpoint_failure_preserves_retry(self) -> None:
        """Retry an uncommitted item even when a later checkpoint succeeds."""
        save = State.save

        def fail_first(state: State) -> None:
            if "aa01" not in state.data:
                raise OSError("first checkpoint failed")
            save(state)

        with patch.object(State, "save", fail_first):
            result = self.apply_job("videos")
        self.assertEqual(result["archived"], 1)
        self.assertEqual(result["failed"][0]["id"], "aa02")
        self.assertTrue((self.recordings["aa02"] / RAW).is_file())
        self.assertFalse(self.recordings["aa01"].exists())
        retry = self.apply_job("videos")
        self.assertEqual(retry["current"], 1)
        self.assertEqual(retry["cache_cleaned"], 1)
        self.assertFalse(self.recordings["aa02"].exists())

    def test_new_legacy_download_is_untouched(self) -> None:
        """Leave files created by a concurrent standalone pku3b download alone."""
        with download_cache.recording_cache("aa01") as cache:
            other = self.cache / "video_download/aa01"
            other.mkdir(parents=True)
            (other / "later.ts").write_bytes(b"in progress")
            (cache.folder / RAW).write_bytes(b"done")
            (cache.folder / f"{RAW}.tmp-123-4").touch()
            self.assertTrue(cache.clear())
        self.assertEqual((other / "later.ts").read_bytes(), b"in progress")
        self.assertFalse(cache.folder.exists())

    def test_first_login_survives_batch_cleanup(self) -> None:
        """Keep newly created sessions while excluding links to unrelated files."""
        with download_cache.download_cache() as folder:
            (folder / "ua-fresh.json").write_bytes(b"fresh")
            (folder / "ua-link.json").symlink_to(self.cache / RAW)
        self.assertEqual((self.cache / "ua-fresh.json").read_bytes(), b"fresh")
        self.assertFalse((self.cache / "ua-link.json").exists())

    def test_lock_and_safe_paths(self) -> None:
        """Reject duplicate recording writers and never follow cache symlinks."""
        with download_cache.recording_cache("aa01") as cache:
            folder = cache.folder
            with self.assertRaises(BlockingIOError), download_cache.recording_cache("aa01"):
                self.fail("second writer acquired recording cache")
            (folder / RAW).symlink_to(self.cache / RAW)
            (folder / "note.txt").write_bytes(b"keep")
            self.assertFalse(cache.clear())
            self.assertTrue((folder / RAW).is_symlink())
            self.assertTrue((folder / "note.txt").exists())
        with self.assertRaises(ValueError), download_cache.recording_cache("../aa01"):
            self.fail("unsafe ID was accepted")


if __name__ == "__main__":
    unittest.main()
