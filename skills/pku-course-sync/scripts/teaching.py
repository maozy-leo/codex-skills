"""Read current-term pku3b 0.17 output. Never log raw CLI output or private URLs."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from enum import StrEnum
from pathlib import Path
from typing import Any

from download_cache import ACTIVE_CACHE

CHINA = timezone(timedelta(hours=8))
ANSI = re.compile(r"\x1b\[[0-9;]*m")
TERM = re.compile(r"^(.+?)\s*[(（](\d{2}|\d{4})[-–]\d{2,4}学年第([12一二])学期.*[)）]$")
CONTENT = re.compile(r"^• \((\w+)\) (.*?) ([_0-9]+:[_0-9]+)$")
VIDEO = re.compile(r"^• (.*?) \((\d{4}-\d\d-\d\d)[^)]*\) ([a-f0-9]{1,16})$")
NOTICE = re.compile(r"^\[\s*\d+\] (.+?) > (.+) ([a-f0-9]{1,16})$")
# Completed attempt labels can include parentheses, as can the assignment title.
TASK = re.compile(r"^(.+?) > (.+?) \((已完成: .+|[^()]*)\) ([a-f0-9]{1,16})$")
EXCLUDE = re.compile(
    r"作业|习题|练习|答案|思考题|问题集|通知|公告|测验|考试|试卷|期中|期末|成绩|分数|二维码|签到|大纲|"
    r"home[\s_-]*work|assignment|problem[\s_-]*set|solution|exercise|"
    r"(?:^|[^a-z])(?:hw|ps|pset|quiz|exam|midterm|final|syllabus|grades?|notice)"
    r"(?:[^a-z]|$)",
    re.I,
)


class CachePolicy(StrEnum):
    """Data freshness for pku3b lists, independent of authentication."""

    REFRESH = "refresh"
    PREFER_CACHE = "prefer-cache"


class SyncError(Exception):
    """A safe diagnostic for interactive and scheduled runs."""


def executable(name: str) -> str:
    """Locate a dependency even when a scheduler provides a minimal PATH.

    Args:
        name: Executable basename.

    Returns:
        Absolute path to the program.
    """
    found = shutil.which(name)
    if found:
        return found

    roots = [Path.home() / ".cargo/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    if name == "soffice":
        roots.extend([
            Path("/Applications/LibreOffice.app/Contents/MacOS"),
            Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override",
        ])
    for root in roots:
        path = root / name
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    raise SyncError(f"缺少可执行程序 {name}")


def run_cli(*args: str, timeout: int = 180) -> str:
    """Run pku3b without a shell, interactive prompts or unfiltered diagnostics.

    Args:
        args: Individual CLI arguments.
        timeout: Maximum execution time in seconds.

    Returns:
        Plain output with terminal styling removed.
    """
    env = dict(os.environ, RUST_LOG="warn")
    cache = ACTIVE_CACHE.get()
    if cache is not None:
        env["PKU3B_CACHE_DIR"] = str(cache)
    if args[:2] == ("v", "down"):
        env["PATH"] = str(Path(executable("ffmpeg")).parent) + os.pathsep + env.get("PATH", "")
    try:
        result = subprocess.run(
            [executable("pku3b"), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired:
        raise SyncError(f"pku3b {args[0]} 超时") from None

    if result.returncode:
        message = "调用失败，请检查登录、网络或目标条目"
        if "E21" in result.stderr:
            message = "登录被限频，请稍后再试"
        elif args[:2] == ("a", "down-sub") and "本次提交没有附件" in result.stderr:
            message = "本次提交没有附件"
        elif "--cache-policy" in args and "--cache-policy" in result.stderr:
            message = "不支持 --cache-policy，请升级 maozy-leo/pku3b 后重试"
        elif "OTP" in result.stderr or "terminal" in result.stderr:
            message = "请在终端交互登录后重试"
        raise SyncError(f"pku3b {args[0]} {message}")
    if re.search(r"结果可能不完整|give up content page|from_element error", result.stderr):
        raise SyncError("教学网返回不完整的列表，本次不更新记录")
    return ANSI.sub("", result.stdout)


@dataclass(frozen=True)
class Item:
    """One catalog entry. Only validated video IDs may identify a cache directory."""

    key: str
    course: str
    term: str
    title: str
    day: str = ""
    count: int = 1

    @property
    def signature(self) -> list[str | int]:
        return [self.title, self.day, self.count]


def course_info(header: str) -> tuple[str, str]:
    """Derive the directory from the semester printed by Blackboard.

    Args:
        header: Course title including its academic year and semester.

    Returns:
        Course name and calendar term such as 2026秋.
    """
    match = TERM.fullmatch(header)
    if not match:
        raise SyncError("无法识别课程或学期，已停止以免归档到错误目录")
    name, year, half = match.groups()
    start = int(year) + (2000 if len(year) == 2 else 0)
    term = f"{start}秋" if half in ("1", "一") else f"{start + 1}春"
    return name.strip(), term


def content_info(kind: str, title: str) -> tuple[str, int]:
    """Separate the displayed title and number of available files.

    Args:
        kind: Content type printed by pku3b.
        title: Title including the optional attachment count.

    Returns:
        Clean title and total file count, including any direct download.
    """
    attachments = re.search(r" \[(\d+) 附件\]$", title)
    count = int(kind == "File")
    if not attachments:
        return title, count
    return title[:attachments.start()], count + int(attachments[1])


def parse_catalog(text: str, videos: bool) -> list[Item]:
    """Read an entire course catalog and reject ambiguous headers.

    Args:
        text: Plain current-term video or content list.
        videos: Select the video list format.

    Returns:
        Recordings or file-bearing non-assignment materials.
    """
    course = term = ""
    items: dict[str, Item] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or (videos and line == "> 课程回放 <"):
            continue
        if not line.startswith("•"):
            header = line[1:-1] if videos and line.startswith("[") and line.endswith("]") else line
            course, term = course_info(header)
            continue

        match = (VIDEO if videos else CONTENT).fullmatch(line)
        if not course or not match:
            raise SyncError("课程列表格式不兼容，未执行下载")
        if videos:
            title, day, key = match.groups()
            date.fromisoformat(day)
            item = Item(
                key=key,
                course=course,
                term=term,
                title=title,
                day=day,
            )
        else:
            kind, title, key = match.groups()
            if kind not in {"File", "Document"} or EXCLUDE.search(title):
                continue
            title, count = content_info(kind, title)
            if not count:
                continue
            item = Item(
                key=key,
                course=course,
                term=term,
                title=title,
                count=count,
            )
        if key in items and items[key] != item:
            raise SyncError("重复的条目 ID 对应不同内容")
        items[key] = item
    return list(items.values())


@dataclass(frozen=True)
class Message:
    """A notice or pending assignment with an optional absolute due time."""

    key: str
    label: str
    due: datetime | None = None
    status: str = ""


def parse_deadline(value: str, observed: datetime) -> datetime | None:
    """Translate pku3b's relative counter to a stable minute in China.

    Args:
        value: Countdown string such as 'in 1d 2h 3m 4s', or a status.
        observed: Time when the CLI completed, with timezone.

    Returns:
        Nearest minute of the estimated deadline, or None without a counter.
    """
    counter = re.fullmatch(r"in (?:(\d+)d )?(?:(\d+)h )?(?:(\d+)m )?(\d+)s", value)
    if not counter:
        return None

    days, hours, minutes, seconds = (int(v or 0) for v in counter.groups())
    delta = timedelta(
        days=days,
        hours=hours,
        minutes=minutes,
        seconds=seconds,
    )
    due = observed.astimezone(CHINA) + delta + timedelta(seconds=30)
    return due.replace(second=0, microsecond=0)


def parse_messages(text: str, observed: datetime | None = None) -> list[Message]:
    """Parse a counted list and reject missing records before advancing state.

    Args:
        text: Announcement or unfinished assignment output with ANSI removed.
        observed: CLI finish time for assignments. Omit for announcements.

    Returns:
        Unique, typed messages with compact titles.
    """
    header, _, body = text.partition("\n")
    title = "未完成作业" if observed else "课程公告"
    total = re.fullmatch(rf">\s*{title} \((\d+)\)\s*<", header.strip())
    if not total:
        raise SyncError(f"无法读取{title}列表标题")
    if not observed:
        # Titles can contain literal newlines. A numbered prefix starts each item.
        body = re.sub(r"\n(?!\[\s*\d+\] )", " ", body.strip())
    messages: dict[str, Message] = {}
    pattern = TASK if observed else NOTICE
    for line in body.splitlines():
        match = pattern.fullmatch(line.strip())
        if not match:
            continue
        course, subject, *fields, key = match.groups()
        status = fields[0] if fields else ""
        due = parse_deadline(status, observed) if observed else None
        label = " ".join(f"{course} · {subject}".split())
        messages[key] = Message(
            key=key,
            label=label,
            due=due,
            status=status,
        )
    if len(messages) != int(total[1]):
        raise SyncError(f"{title}数量不匹配，已保留上次状态")
    return list(messages.values())


def query_messages(
    cache_policy: CachePolicy,
) -> tuple[list[Message], list[Message]]:
    """Read announcements and unfinished assignments under one cache policy.

    Args:
        cache_policy: Refresh both lists or reuse valid cached data.

    Returns:
        Current-term notices and unfinished assignments, in CLI order.

    Raises:
        SyncError: If either list fails or is incomplete. Never retry with stale data.
    """
    options = ("ls", "--cache-policy", cache_policy.value)
    notices = parse_messages(run_cli("ann", *options))
    pending = run_cli("a", *options)
    return notices, parse_messages(pending, datetime.now(UTC))


def display(report: dict[str, Any]) -> None:
    """Print one JSON result for Codex.

    Args:
        report: Non-secret command result.

    Returns:
        None.
    """
    print(json.dumps(report, ensure_ascii=False, indent=2))
