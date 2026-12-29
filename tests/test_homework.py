"""Offline integration tests for the manual homework command."""

import io
import os
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/pku-course-sync/scripts"
sys.path.insert(0, str(SCRIPTS))

import homework
import sync
from teaching import SyncError, parse_catalog

ASSIGNMENTS = """> 所有作业 (包括已完成) (3) <

示例课 > 实验 (1) (in 1d 2s) a1

提交报告和代码
使用数据 https://example.org/file?token=private，注意单位

[附件] 题目.pdf
[附件] 模板.py

另一门课 > 实验 (1) (已完成: 第一次尝试 (满分) 12:30) b2

[附件] 教师要求.pdf

示例课 > 读书笔记 (无截止时间) c3

请阅读课程资料。
"""
RESOURCES = """示例课(26-27学年第1学期)
• (Document) 作业一 [2 附件] _1_1:_2_1
• (File) Homework 2 _1_1:_3_1
• (Assignment) 实验 (1) [2 附件] _1_1:_4_1
• (Document) 说明 _1_1:_5_1
"""
PDF = b"%PDF-1.7\nteacher\n%%EOF"


def execute(*options: str) -> dict[str, Any]:
    """Run the manual command through its actual parser and dispatch.

    Args:
        options: Command-line arguments after homework.

    Returns:
        Structured report from the command, without printing it.
    """
    argv = ["sync.py", "homework", *options]
    with patch.object(sys, "argv", argv):
        return sync.execute(sync.arguments())


class HomeworkTests(unittest.TestCase):
    def setUp(self) -> None:
        """Prepare an isolated download folder for each test. Returns None."""
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name).resolve() / "作业"
        cache = self.folder.parent / "pku3b"
        self.enterContext(patch.dict(os.environ, PKU3B_CACHE_DIR=str(cache)))
        self.options = ["--apply", "--dir", str(self.folder)]
        self.files: dict[str, bytes] = {}
        self.calls: list[tuple[str, ...]] = []
        cli = patch.object(homework, "run_cli", side_effect=self.simulate_cli)
        cli.start()
        self.addCleanup(cli.stop)

    def simulate_cli(self, *args: str, timeout: int = 180) -> str:
        """Record requests and emulate pku3b writing to its output folder.

        Args:
            args: CLI command and arguments.
            timeout: Allowed CLI runtime in seconds.

        Returns:
            Fake list or download status.
        """
        self.calls.append(args)
        if args[1] == "ls":
            return ASSIGNMENTS if args[0] == "a" else RESOURCES

        self.assertIn(args[1], ("down", "down-sub"))
        for name, content in self.files.items():
            Path(args[-1], name).write_bytes(content)
        return "Filtered files: 1\n" if "--include-file" in args else "Done."

    def test_preview_is_scoped_and_read_only(self) -> None:
        """Read multiline requirements without downloading or journaling. Returns None."""
        with patch.object(sync, "journal") as journal:
            report = execute("--course", "示例课")
            journal.assert_not_called()
        self.assertEqual(self.calls, [("a", "ls", "--all", "--cache-policy", "refresh")])
        first, second = report["entries"]
        self.assertEqual(first["title"], "实验 (1)")
        self.assertEqual(first["attachments"], ["题目.pdf", "模板.py"])
        self.assertIn("报告和代码\n使用数据 [链接]，注意单位", first["requirements"])
        self.assertNotIn("private", str(report))
        self.assertEqual(second["attachments"], [])
        self.assertFalse(self.folder.exists())

    def test_require_one_target_and_reject_incomplete_lists(self) -> None:
        """Never fall back to downloading unrelated files. Returns None."""
        with redirect_stderr(io.StringIO()):
            for options in (self.options, ["--id", "a1", "--apply"], ["--file", "题目.pdf"]):
                with self.subTest(options=options), self.assertRaises(SystemExit):
                    execute(*options)
        self.assertFalse(self.calls)
        with self.assertRaises(SyncError):
            homework.parse_assignments(ASSIGNMENTS.replace("(3)", "(4)"), False)
        with self.assertRaises(SyncError):
            execute(
                "--course",
                "示例课",
                "--id",
                "b2",
                *self.options,
            )
        with self.assertRaises(SyncError):
            execute("--id", "c3", *self.options)
        self.assertTrue(all(call[1] == "ls" for call in self.calls))
        self.assertFalse(self.folder.exists())

    def test_teacher_files_preserve_existing_work(self) -> None:
        """Keep both changed files and the original code as inert bytes. Returns None."""
        self.folder.mkdir()
        original = self.folder / "题目.pdf"
        original.write_bytes(b"personal")
        self.files = {"题目.pdf": PDF, "模板.py": b"raise RuntimeError()"}
        first = execute("--id", "a1", *self.options)
        self.assertEqual(self.calls[-1][:-1], ("a", "down", "a1", "-d"))
        self.assertEqual(execute("--id", "a1", *self.options)["files"], first["files"])
        self.assertEqual(original.read_bytes(), b"personal")
        self.assertEqual((self.folder / "题目_2.pdf").read_bytes(), PDF)
        self.assertEqual((self.folder / "模板.py").read_bytes(), self.files["模板.py"])

    def test_completed_assignment_and_submission_are_separate(self) -> None:
        """Use the correct command for each side of a completed task. Returns None."""
        self.files = {"教师要求.pdf": PDF}
        execute("--id", "b2", *self.options)
        self.assertEqual(self.calls[-1][:-1], ("a", "down", "b2", "--all-term", "-d"))
        self.files = {"报告.txt": b"answer"}
        report = execute(
            "--source",
            "submission",
            "--id",
            "b2",
            *self.options,
        )
        self.assertEqual(self.calls[-1][:-1], ("a", "down-sub", "b2", "-d"))
        self.assertNotIn("教师要求.pdf", str(report))
        self.assertEqual(report["files"], [str(self.folder / "报告.txt")])

    def test_content_exact_name_without_weakening_scheduled_filters(self) -> None:
        """Treat special characters literally and filter before transfer. Returns None."""
        self.assertEqual(parse_catalog(RESOURCES, False), [])
        options = ["--source", "content", "--course", "示例课", "--all-term"]
        items = execute(*options)["entries"]
        self.assertEqual([entry["count"] for entry in items], [2, 1, 2])
        name = "数据 (1)+.csv"
        self.files = {name: b"id,value\n"}
        execute(
            *options,
            "--id",
            "_1_1:_2_1",
            "--file",
            name,
            *self.options,
        )
        command = self.calls[-1]
        self.assertEqual(command[:4], ("cc", "down", "_1_1:_2_1", "--all-term"))
        pattern = command[command.index("--include-file") + 1]
        self.assertRegex(name, pattern)
        self.assertNotRegex("数据 (1)+.csv.bak", pattern)
        self.assertEqual((self.folder / name).read_bytes(), self.files[name])

    def test_partial_or_invalid_download_leaves_no_files(self) -> None:
        """Do not publish incomplete groups or an HTML login page. Returns None."""
        for files in ({"题目.pdf": PDF}, {"题目.pdf": b"<html>login", "模板.py": b"pass"}):
            self.files = files
            with self.assertRaises(SyncError):
                execute("--id", "a1", *self.options)
            self.assertEqual(list(self.folder.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
