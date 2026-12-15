"""Inspect homework and fetch a single selected entry outside scheduled jobs."""

from __future__ import annotations

import argparse
import re
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from archive import clean_name, publish, validate
from teaching import CONTENT, TASK, SyncError, content_info, course_info, run_cli

LINK = re.compile(r"https?://[^\s，。；、）]+", re.I)


@dataclass
class Entry:
    """One assignment, current submission or course content item."""

    id: str
    course: str
    title: str
    status: str = ""
    requirements: str = ""
    attachments: list[str] | None = None
    count: int | None = None
    term: str = ""


def parse_assignments(text: str, submissions: bool) -> list[Entry]:
    """Associate instructions and teacher files with counted assignment headers.

    Args:
        text: Plain pku3b assignment list including completed work.
        submissions: Only show completed work, without teacher attachment details.

    Returns:
        Entries in CLI order. Submission filenames are unknown until download.
    """
    heading, _, body = text.partition("\n")
    total = re.fullmatch(r">\s*所有作业 \(包括已完成\) \((\d+)\)\s*<", heading.strip())
    if not total:
        raise SyncError("无法识别全部作业列表，请检查 pku3b 版本")

    entries: dict[str, Entry] = {}
    current: Entry | None = None
    # Assignment prose may contain signed links. Keep the surrounding instructions.
    body = LINK.sub("[链接]", body)
    for line in body.splitlines():
        match = TASK.fullmatch(line.strip())
        if match:
            course, title, status, key = match.groups()
            if key in entries:
                raise SyncError("作业 ID 重复，请核对列表")
            current = Entry(
                id=key,
                course=course,
                title=title,
                status=status,
                attachments=None if submissions else [],
                count=None if submissions else 0,
            )
            entries[key] = current
        elif current and current.attachments is not None:
            if line.startswith("[附件] "):
                current.attachments.append(line.removeprefix("[附件] ").strip())
                current.count = len(current.attachments)
            else:
                current.requirements += line + "\n"

    if len(entries) != int(total[1]):
        raise SyncError("作业数量不匹配，无法确认要求和附件所属作业")
    for entry in entries.values():
        entry.requirements = entry.requirements.strip()
    if submissions:
        return [entry for entry in entries.values() if entry.status.startswith("已完成:")]
    return list(entries.values())


def parse_resources(text: str) -> list[Entry]:
    """List teacher resources without applying the scheduled slide filters.

    Args:
        text: Plain pku3b course content list.

    Returns:
        Entries with downloadable files, including homework datasets and templates.
    """
    course = term = ""
    resources: list[Entry] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if not line.startswith("•"):
            course, term = course_info(line)
            continue

        match = CONTENT.fullmatch(line)
        if not course or not match:
            raise SyncError("课程内容列表格式不兼容，未执行下载")
        kind, title, key = match.groups()
        title, count = content_info(kind, title)
        if count:
            entry = Entry(
                id=key,
                course=course,
                title=LINK.sub("[链接]", title),
                term=term,
                count=count,
            )
            resources.append(entry)
    return resources


def select_entries(args: argparse.Namespace) -> list[Entry]:
    """Resolve the requested course and ID before any file transfer.

    Args:
        args: Manual homework options parsed by sync.py.

    Returns:
        Matching entries or a safe error when a selector cannot be resolved.
    """
    terms = ["--all-term"] if args.all_term else []
    if args.source == "content":
        courses = ["--course-title", args.course] if args.course else []
        text = run_cli(
            "cc",
            "ls",
            *courses,
            *terms,
        )
        entries = parse_resources(text)
    else:
        text = run_cli(
            "a",
            "ls",
            "--all",
            "--cache-policy",
            "refresh",
            *terms,
        )
        entries = parse_assignments(text, args.source == "submission")

    if args.course:
        entries = [entry for entry in entries if entry.course == args.course]
    if args.id is not None:
        entries = [entry for entry in entries if entry.id == args.id]
        if len(entries) != 1:
            raise SyncError("当前范围未找到唯一条目，请核对来源、课程、学期和 ID")
    return entries


def download_command(args: argparse.Namespace, entry: Entry, stage: Path) -> list[str]:
    """Build an argument vector restricted to a single selected item.

    Args:
        args: Validated manual download options.
        entry: Exact entry resolved from the corresponding list.
        stage: Empty private directory on the target filesystem.

    Returns:
        Arguments for pku3b, without a shell or interactive selection.
    """
    terms = ["--all-term"] if args.all_term else []
    if args.source == "content":
        command = ["cc", "down", entry.id, *terms]
        if args.file:
            # Escape only Rust regex metacharacters. Spaces must stay literal.
            name = re.sub(r"([\\.^$|?*+()\[\]{}])", r"\\\1", args.file)
            command.extend(["--include-file", f"^{name}$"])
        return [*command, "-o", str(stage)]

    action = "down-sub" if args.source == "submission" else "down"
    # pku3b a down hides completed assignments unless --all-term is set.
    if action == "down" and entry.status.startswith("已完成:"):
        terms = ["--all-term"]
    return ["a", action, entry.id, *terms, "-d", str(stage)]


def fetch_files(args: argparse.Namespace, entry: Entry, stage: Path) -> list[Path]:
    """Stage one entry and verify all files before publishing any of them.

    Args:
        args: Validated manual download options.
        entry: Exact entry resolved from the corresponding list.
        stage: Empty private directory on the target filesystem.

    Returns:
        Validated regular files. Missing or colliding downloads fail as a group.
    """
    result = run_cli(*download_command(args, entry, stage), timeout=900)
    expected = entry.count
    if args.file:
        filtered = re.search(r"^Filtered files: (\d+)\s*\Z", result, re.M)
        if not filtered or int(filtered[1]) + 1 != expected:
            raise SyncError("未能精确匹配一个附件，请核对文件名和 pku3b 版本")
        expected = 1

    files = sorted(stage.iterdir())
    if not files or (expected is not None and len(files) != expected):
        raise SyncError("没有匹配的附件或数量不符，请核对文件名和条目")
    for path in files:
        if path.is_symlink() or not path.is_file():
            raise SyncError("下载结果包含非常规文件")
        try:
            validate(path)
        except zipfile.BadZipFile:
            raise SyncError("Office 附件结构不完整") from None
    return files


def handle_homework(args: argparse.Namespace) -> dict[str, Any]:
    """Preview entries or save one selection without touching any sync journal.

    Args:
        args: Manual homework options, with ID and destination required to apply.

    Returns:
        Selected metadata and local paths. No raw links or CLI diagnostics.
    """
    entries = select_entries(args)
    report: dict[str, Any] = {
        "source": args.source,
        "entries": [asdict(entry) for entry in entries],
    }
    if args.file:
        report["requested_file"] = args.file
    if not args.apply:
        return report

    if len(entries) != 1 or not args.id or not args.dir:
        raise SyncError("手动下载作业附件需唯一 ID 和目标目录")
    entry = entries[0]
    if entry.count == 0:
        raise SyncError("作业页没有附件，请查看文字要求或老师另发的课程内容")
    folder = args.dir.expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".pku-hw-", dir=folder) as work:
        files = fetch_files(args, entry, Path(work))
        targets = [folder / clean_name(path.name) for path in files]
        report["files"] = [
            str(publish(path, target, keep_names=True))
            for path, target in zip(files, targets, strict=True)
        ]
    return report
