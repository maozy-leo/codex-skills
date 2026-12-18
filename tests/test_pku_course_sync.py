"""Offline behavior tests for pku-course-sync. No account or network required."""

import os
import sys
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/pku-course-sync/scripts"
sys.path.insert(0, str(SCRIPTS))

import alerts
import archive
import sync
import teaching
import video_cache
from state import State, journal
from teaching import Message, SyncError, parse_catalog, parse_messages

COURSE = "示例课(25-26学年第2学期本研合上)"
CONTENT = f"""{COURSE}
• (Assignment) 第一讲 [1 附件] _1_1:_2_1
• (File) Homework3 _1_1:_3_1
• (Document) 课程作业 [4 附件] _1_1:_4_1
• (File) PS2_solution _1_1:_5_1
• (File) HW1 Recitation _1_1:_6_1
• (Document) 章节讲义 [2 附件] _1_1:_7_1
• (File) 例题 _1_1:_8_1
• (File) PSet 3 _1_1:_9_1
• (File) 第三周思考题 _1_1:_10_1
• (File) 课程通知 _1_1:_11_1
"""
VIDEOS = f"""> 课程回放 <

[{COURSE}]
• 课程 (上) (2026-03-09 08:00:00) aabb01
• 课程 (下) (2026-03-09 10:00:00) aabb02
• 课程 (上) (2026-03-10 08:00:00) aabb03
"""


def fake_video(*args: str, timeout: int) -> str:
    """Simulate one MP4 per recording ID in the requested staging directory.

    Args:
        args: Arguments to the pku3b video download command.
        timeout: Unused CLI timeout in seconds.

    Returns:
        Empty stdout after writing a file with an MP4 header.
    """
    Path(args[-1], "raw.mp4").write_bytes(b"\x00\x00\x00\x18ftyp" + args[2].encode())
    return ""


class CatalogTests(unittest.TestCase):
    def test_homework_excluded_even_as_ordinary_file(self) -> None:
        """Exercise type and title exclusions. Returns None."""
        items = parse_catalog(CONTENT, False)
        self.assertEqual([item.count for item in items], [2, 1])
        self.assertEqual(items[0].term, "2026春")

    def test_generic_basename_uses_lesson_title(self) -> None:
        """A generic filename gets a useful title without changing good names. Returns None."""
        entry = parse_catalog(CONTENT, False)[1]
        self.assertEqual(archive.material_name(Path("download.PDF"), entry), "例题.pdf")
        self.assertEqual(archive.material_name(Path("Lecture 1.pdf"), entry), "Lecture 1.pdf")

    def test_counted_notices_with_wrapped_titles(self) -> None:
        """Verify titles can wrap but missing entries prevent a baseline. Returns None."""
        notices = "> 课程公告 (2) <\n[ 1] A > a\nb ac\n[ 2] B > cc df\n"
        self.assertEqual(parse_messages(notices)[0].label, "A · a b")
        with self.assertRaises(SyncError):
            parse_messages(notices.replace("(2)", "(3)"))

    def test_countdown_to_stable_deadline(self) -> None:
        """Time counters change without producing new due times. Returns None."""
        text = "> 未完成作业 (1) <\nA > Essay (1) (in 1d 2h 3m 4s) a1"
        now = datetime.fromisoformat("2026-03-10T02:10:55+08:00")
        task = parse_messages(text, now)[0]
        other = parse_messages(text.replace("4s", "1s"), now + timedelta(seconds=3))[0]
        self.assertEqual(task.due, other.due)
        self.assertEqual(task.due.isoformat(), "2026-03-11T04:14:00+08:00")


class LocalTests(unittest.TestCase):
    def setUp(self) -> None:
        """Create an empty, private archive and journal. Returns None."""
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.state = State(self.root / "journal.json")
        self.cache_root = self.root / "pku3b"
        self.enterContext(patch.dict(os.environ, PKU3B_CACHE_DIR=str(self.cache_root)))

    def test_query_policy_and_delivery_are_independent(self) -> None:
        """Exercise real argument parsing and both list calls with no network.

        Returns:
            None. Preview and scheduled defaults must both allow explicit overrides.
        """
        cases = [
            ([], "refresh"),
            (["--apply"], "prefer-cache"),
            (["--cache-policy", "prefer-cache"], "prefer-cache"),
            (["--apply", "--cache-policy", "refresh"], "refresh"),
        ]
        for options, policy in cases:
            argv = ["sync", "alerts", "--state-dir", str(self.root), *options]
            responses = ["> 课程公告 (0) <", "> 未完成作业 (0) <"]
            with (
                self.subTest(options=options),
                patch.object(sys, "argv", argv),
                patch.object(teaching, "run_cli", side_effect=responses) as query,
                patch.object(alerts, "bark_key", return_value=""),
                patch.object(alerts, "send_bark") as send,
            ):
                report = sync.execute(sync.arguments())
                expected_calls = [
                    call(
                        command,
                        "ls",
                        "--cache-policy",
                        policy,
                    )
                    for command in ("ann", "a")
                ]
                self.assertEqual(query.call_args_list, expected_calls)
                self.assertEqual(report["cache_policy"], policy)
                self.assertEqual("preview" in report, "--apply" not in options)
                send.assert_not_called()

    def test_refresh_failure_does_not_retry_or_acknowledge(self) -> None:
        """Fail after reading notices without using stale jobs or updating state.

        Returns:
            None. The previous notification baseline stays unchanged.
        """
        self.state.data["sent"] = {"existing": "revision"}
        self.state.save()
        baseline = self.state.path.read_bytes()
        responses = ["> 课程公告 (1) <\n[ 1] A > New ab", SyncError("offline")]
        with (
            patch.object(teaching, "run_cli", side_effect=responses) as query,
            patch.object(alerts, "send_bark") as send,
            self.assertRaises(SyncError),
        ):
            alerts.check_alerts(self.state, True, teaching.CachePolicy.REFRESH)

        self.assertEqual(query.call_count, 2)
        self.assertEqual(self.state.path.read_bytes(), baseline)
        send.assert_not_called()

    def test_old_cli_does_not_fall_back_to_cache(self) -> None:
        """Explain missing cache policy support without exposing stderr.

        Returns:
            None. Unsupported arguments must stop the query before any retry.
        """
        with (
            patch.object(teaching, "executable", return_value="pku3b"),
            patch.object(teaching.subprocess, "run") as run,
            self.assertRaisesRegex(SyncError, "请升级") as error,
        ):
            run.return_value.returncode = 2
            run.return_value.stderr = "unexpected argument '--cache-policy' private"
            teaching.query_messages(teaching.CachePolicy.REFRESH)

        run.assert_called_once()
        self.assertNotIn("private", str(error.exception))

    def test_exclusive_lock(self) -> None:
        """Only one writer for a job may run at once. Returns None."""
        with journal(self.root, "test", True):
            with self.assertRaises(SyncError):
                with journal(self.root, "test", True):
                    self.fail("second lock acquired")

    def test_first_run_and_deferred_bark_delivery(self) -> None:
        """Old notices stay silent and unsuccessful alerts remain pending. Returns None."""
        notices = [Message("a", "Old")]
        with (
            patch.object(alerts, "query_messages", return_value=(notices, [])),
            patch.object(alerts, "bark_key", return_value="") as key,
            patch.object(alerts, "send_bark") as send,
        ):
            alerts.check_alerts(self.state, True)
            notices.append(Message("b", "New"))
            self.assertEqual(alerts.check_alerts(self.state, True)["pending"], 1)
            send.assert_not_called()
            key.return_value = "dummy"
            send.side_effect = SyncError("offline")
            with self.assertRaises(SyncError):
                alerts.check_alerts(self.state, True)
            send.side_effect = None
            self.assertEqual(alerts.check_alerts(self.state, True)["sent"], 1)
            self.assertEqual(alerts.check_alerts(self.state, True)["sent"], 0)
            self.assertNotIn("dummy", self.state.path.read_text())

    def test_bark_application_error(self) -> None:
        """An HTTP 200 containing a Bark rejection must not count. Returns None."""
        with patch("alerts.http.client.HTTPSConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"code":400}'
            with self.assertRaises(SyncError):
                alerts.send_bark("dummy", "Test")
            response.read.return_value = b'{"code":200}'
            alerts.send_bark("dummy", "Test")

    def test_three_day_reminder_and_later_windows(self) -> None:
        """Check the 72-hour boundary and one delivery per window. Returns None."""
        due = datetime.fromisoformat("2026-12-20T18:00:00+08:00")
        task = Message("lab", "实验报告", due)
        sent: dict[str, str] = {}
        before = due - timedelta(days=3, seconds=1)
        self.assertIsNone(alerts.deadline_event(task, before, sent))

        for hours in (72, 24, 3, 1):
            with self.subTest(hours=hours):
                now = due - timedelta(hours=hours)
                event = alerts.deadline_event(task, now, sent)
                self.assertIsNotNone(event)
                self.assertEqual(event.key, f"deadline:lab:{hours}")
                sent[event.key] = event.revision
                later = now + timedelta(minutes=30)
                self.assertIsNone(alerts.deadline_event(task, later, sent))

    def test_deadline_windows_and_extensions(self) -> None:
        """Skip stale windows, suppress duplicates and respect changed due dates. Returns None."""
        now = datetime.now(UTC)
        task = Message("t", "A", now + timedelta(minutes=50))
        alert = alerts.deadline_event(task, now, {})
        self.assertTrue(alert.key.endswith(":1"))
        sent = {alert.key: alert.revision}
        self.assertIsNone(alerts.deadline_event(task, now, sent))
        extended = Message("t", "A", now + timedelta(minutes=55))
        self.assertIsNotNone(alerts.deadline_event(extended, now, sent))
        self.assertIsNone(alerts.deadline_event(task, now + timedelta(hours=2), sent))

    def test_material_reuse_repair_and_renaming(self) -> None:
        """Keep prior work, repair missing files and preserve changed versions. Returns None."""
        item = parse_catalog(CONTENT, False)[1]
        folder = self.root / item.term / item.course / "lecture notes"
        folder.mkdir(parents=True)
        old = folder / "个人命名.pdf"
        original = b"%PDF-1.7\nold\n%%EOF"
        old.write_bytes(original)
        job = archive.Archive(self.root, self.state)

        def fake_download(*args: str, timeout: int = 180) -> str:
            if "--help" in args:
                return "--include-file --exclude-file"
            Path(args[-1], "讲义.pdf").write_bytes(original)
            return "Filtered files: 0"

        with patch.object(archive, "run_cli", side_effect=fake_download) as fetch:
            job.sync([item], False, None)
            fetch.assert_not_called()
            job.sync([item], True, None)
            job.sync([item], True, None)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(list(folder.iterdir()), [old])
            old.unlink()
            job.sync([item], True, None)
            self.assertEqual(fetch.call_count, 4)
            (folder / "讲义.pdf").write_bytes(b"personal")
            job.sync([item], True, None)
            self.assertEqual((folder / "讲义.pdf").read_bytes(), b"personal")
            self.assertEqual((folder / "讲义_2.pdf").read_bytes(), original)

    def test_mixed_attachments_filtered_before_transfer(self) -> None:
        """Require filename filtering before downloading a document. Returns None."""
        item = parse_catalog(CONTENT, False)[0]

        def filtered(*args: str, timeout: int) -> str:
            self.assertIn("--include-file", args)
            pattern = args[args.index("--exclude-file") + 1]
            self.assertRegex("作业2.pdf", pattern)
            self.assertRegex("PSet 3.pdf", pattern)
            self.assertNotRegex("lecture.pdf", pattern)
            Path(args[-1], "lecture.pdf").write_bytes(b"%PDF-1.7\nlecture\n%%EOF")
            return "Filtered files: 1\n"

        with patch.object(archive, "run_cli", side_effect=filtered):
            files = archive.download_item(item, self.root)
            self.assertEqual(files, [self.root / "lecture.pdf"])

    def test_batch_video_and_date_filter(self) -> None:
        """Filter dates, avoid same-day collisions and skip completed videos. Returns None."""
        options = ["sync", "videos", "--course", "示例课", "--until", "2026-03-09"]
        with patch.object(sys, "argv", options), patch.object(sync, "run_cli", return_value=VIDEOS):
            items = sync.select_items(sync.arguments())
        self.assertEqual(len(items), 2)

        job = archive.Archive(self.root, self.state)
        with patch.object(archive, "run_cli", side_effect=fake_video) as fetch:
            self.assertEqual(job.sync(items, True, None)["archived"], 2)
            self.assertEqual(job.sync(items, True, None)["current"], 2)
            self.assertEqual(fetch.call_count, 2)
        folder = self.root / "2026春/示例课/videos"
        self.assertTrue((folder / "示例课_2026-03-09.mp4").exists())
        self.assertTrue((folder / "示例课_2026-03-09_2.mp4").exists())

    def test_videos_use_downloads_for_preview_and_apply(self) -> None:
        """Check flat video placement, name collisions and repeat runs offline."""
        home = self.root.resolve()
        downloads = home / "Downloads"
        options = ["sync", "videos", "--id", "aabb03", "--state-dir", str(home)]
        recording = b"\x00\x00\x00\x18ftyprecording"

        def fake_video(*args: str, timeout: int) -> str:
            Path(args[-1], "raw.mp4").write_bytes(recording)
            return ""

        with (
            patch.object(Path, "home", return_value=home),
            patch.object(sync, "DEFAULT_ROOT", home / "Desktop/files"),
            patch.object(sys, "argv", options),
            patch.object(sync, "run_cli", return_value=VIDEOS),
            patch.object(archive, "run_cli", side_effect=fake_video) as fetch,
        ):
            preview = sync.execute(sync.arguments())
            self.assertEqual(preview["plan"][0]["folder"], str(downloads))
            self.assertFalse(downloads.exists())
            fetch.assert_not_called()

            downloads.mkdir()
            existing = downloads / "示例课_2026-03-10.mp4"
            existing.write_bytes(b"original")
            (downloads / "unrelated.mp4").write_bytes(recording)
            options.append("--apply")
            report = sync.execute(sync.arguments())
            self.assertEqual(report["archived"], 1)
            self.assertEqual(report["cache_cleaned"], 0)
            self.assertEqual(report["cache_cleanup_failed"], [])
            self.assertEqual(existing.read_bytes(), b"original")
            saved = downloads / "示例课_2026-03-10_2.mp4"
            self.assertEqual(saved.read_bytes(), recording)
            self.assertEqual(sync.execute(sync.arguments())["current"], 1)
            fetch.assert_called_once()

    def test_cache_locations_match_pku3b(self) -> None:
        """Respect CLI overrides and macOS and Linux cache defaults."""
        self.assertEqual(video_cache.cache_root(), self.cache_root)
        with patch.dict(os.environ, HOME=str(self.root)):
            del os.environ["PKU3B_CACHE_DIR"]
            with patch.object(sys, "platform", "darwin"):
                expected = self.root / "Library/Caches/org.sshwy.pku3b"
                self.assertEqual(video_cache.cache_root(), expected)
            with patch.object(sys, "platform", "linux"):
                os.environ["XDG_CACHE_HOME"] = "relative"
                self.assertEqual(video_cache.cache_root(), self.root / ".cache/pku3b")
                os.environ["XDG_CACHE_HOME"] = str(self.root / "xdg")
                self.assertEqual(video_cache.cache_root(), self.root / "xdg/pku3b")

    def test_only_newly_saved_video_cache_is_cleaned(self) -> None:
        """Clean one completed recording and preserve sessions and other downloads."""
        item = parse_catalog(VIDEOS, True)[0]
        cache = self.cache_root / "video_download" / item.key
        cache.mkdir(parents=True)
        for name in ("0001.ts", "0002.ts", "merged.ts", "playlist.m3u8"):
            (cache / name).write_bytes(b"cache")
        other = cache.parent / "aabb02"
        other.mkdir()
        (other / "0001.ts").write_bytes(b"in progress")
        session = self.cache_root / "session.json"
        session.write_bytes(b"session")

        job = archive.Archive(self.root, self.state)
        with patch.object(archive, "run_cli", side_effect=fake_video) as fetch:
            job.sync([item], False, None)
            self.assertTrue((cache / "0001.ts").exists())
            report = job.sync([item], True, None)
            self.assertEqual(report["cache_cleaned"], 1)
            self.assertEqual(report["cache_cleanup_failed"], [])
            self.assertFalse(cache.exists())
            self.assertTrue(job.current(item))
            self.assertEqual((other / "0001.ts").read_bytes(), b"in progress")
            self.assertEqual(session.read_bytes(), b"session")

            cache.mkdir()
            (cache / "later.ts").touch()
            self.assertEqual(job.sync([item], True, None)["current"], 1)
            self.assertTrue((cache / "later.ts").exists())
            fetch.assert_called_once()

    def test_video_cache_survives_failed_download_or_checkpoint(self) -> None:
        """Keep resumable files on CLI, validation, publishing or journal failure."""
        item = parse_catalog(VIDEOS, True)[0]
        cache = self.cache_root / "video_download" / item.key
        cache.mkdir(parents=True)
        segment = cache / "001.ts"
        segment.write_bytes(b"resume")

        failures = [
            (archive, "run_cli", SyncError("offline")),
            (archive, "validate", SyncError("invalid MP4")),
            (archive, "publish", OSError("write failed")),
            (self.state, "save", OSError("journal failed")),
        ]
        for module, operation, error in failures:
            with (
                self.subTest(operation=operation),
                patch.object(archive, "run_cli", side_effect=fake_video),
                patch.object(module, operation, side_effect=error),
            ):
                job = archive.Archive(self.root, self.state)
                report = job.sync([item], True, None)
                self.assertEqual(len(report["failed"]), 1)
                self.assertEqual(report["cache_cleaned"], 0)
                self.assertEqual(segment.read_bytes(), b"resume")

    def test_video_cleanup_failure_keeps_completed_download(self) -> None:
        """Reject redirected cache directories without losing the saved MP4."""
        item = parse_catalog(VIDEOS, True)[0]
        parent = self.cache_root / "video_download"
        parent.mkdir(parents=True)
        (parent / item.key).symlink_to(self.root)
        unrelated = self.root / "merged.ts"
        unrelated.write_bytes(b"keep")

        job = archive.Archive(self.root, self.state)
        with patch.object(archive, "run_cli", side_effect=fake_video):
            report = job.sync([item], True, None)
        self.assertEqual(report["archived"], 1)
        self.assertEqual(report["failed"], [])
        self.assertEqual(report["cache_cleanup_failed"][0]["id"], item.key)
        self.assertTrue(job.current(item))
        self.assertEqual(unrelated.read_bytes(), b"keep")

    def test_only_regular_hls_files_are_removed(self) -> None:
        """Reject path traversal, leave unrelated entries and tolerate absent caches."""
        with self.assertRaises(ValueError):
            video_cache.clear_video_cache("../aabb01")
        self.assertFalse(video_cache.clear_video_cache("aabb01"))
        cache = self.cache_root / "video_download/aabb01"
        cache.mkdir(parents=True)
        (cache / "segment.ts").touch()
        (cache / "note.txt").touch()
        (cache / "other").mkdir()
        (cache / "other/keep.ts").touch()
        (cache / "link.ts").symlink_to(cache / "other/keep.ts")
        self.assertTrue(video_cache.clear_video_cache("aabb01"))
        self.assertFalse((cache / "segment.ts").exists())
        self.assertTrue((cache / "link.ts").is_symlink())
        self.assertTrue((cache / "note.txt").exists())
        self.assertTrue((cache / "other/keep.ts").exists())

    def test_archive_roots_keep_course_layout(self) -> None:
        """Keep the course hierarchy for materials and explicitly rooted videos."""
        root = self.root.resolve()
        cases = [
            (["materials"], CONTENT, "slides"),
            (["videos", "--root", str(root)], VIDEOS, "videos"),
        ]
        for options, catalog, folder in cases:
            argv = ["sync", *options, "--state-dir", str(root / "state")]
            with (
                self.subTest(options=options),
                patch.object(sync, "DEFAULT_ROOT", root),
                patch.object(sys, "argv", argv),
                patch.object(sync, "run_cli", return_value=catalog),
            ):
                preview = sync.execute(sync.arguments())
                expected = root / "2026春/示例课" / folder
                self.assertEqual(preview["plan"][0]["folder"], str(expected))

    def test_symbolic_link_cannot_redirect_archive(self) -> None:
        """Reject a destination redirected by a symlink. Returns None."""
        item = parse_catalog(CONTENT, False)[0]
        (self.root / item.term).symlink_to(self.root)
        with self.assertRaises(SyncError):
            archive.folder_for(self.root, item)


if __name__ == "__main__":
    unittest.main()
