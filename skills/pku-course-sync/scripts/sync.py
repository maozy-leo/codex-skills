#!/usr/bin/env python3
"""Preview or run pku3b course synchronization tasks. Python 3.11+."""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from datetime import date
from pathlib import Path

from alerts import check_alerts
from archive import Archive
from download_cache import download_cache
from homework import handle_homework
from state import journal
from teaching import CachePolicy, Item, SyncError, display, parse_catalog, run_cli

DEFAULT_STATE = Path.home() / ".local/state/pku-course-sync"
DEFAULT_ROOT = Path.home() / "Desktop/files"


def arguments() -> argparse.Namespace:
    """Parse a single job. Returns validated command-line options."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="job")
    homework = commands.add_parser("homework", help="手动查看作业要求或下载单个条目的附件")
    homework.add_argument(
        "--source",
        choices=("assignment", "submission", "content"),
        default="assignment",
        help="作业页（默认）、本人当前提交或老师另发的课程内容",
    )
    homework.add_argument("--course", help="精确课程名")
    homework.add_argument("--id", help="单个作业 ID 或课程内容 ID")
    homework.add_argument("--all-term", action="store_true", help="包括往期学期")
    homework.add_argument("--file", help="只下载指定文件名，仅限 content")
    homework.add_argument("--dir", type=Path, help="附件目标目录")
    homework.add_argument("--apply", action="store_true", help="下载所选条目的附件")

    for job in ("alerts", "materials", "videos"):
        sub = commands.add_parser(job)
        sub.add_argument("--apply", action="store_true", help="执行任务，默认仅预览")
        sub.add_argument("--state-dir", type=Path, default=DEFAULT_STATE)
        if job == "alerts":
            sub.add_argument(
                "--cache-policy",
                type=CachePolicy,
                choices=list(CachePolicy),
                help="预览默认 refresh，--apply 默认 prefer-cache，可显式覆盖",
            )
            continue
        sub.add_argument("--course", action="append", help="精确课程名，可重复")
        sub.add_argument("--id", action="append", help="指定条目 ID，可重复")
        sub.add_argument("--limit", type=int, help="最多处理多少个待下载条目")
        if job == "materials":
            sub.add_argument(
                "--root",
                type=Path,
                default=DEFAULT_ROOT,
                help="课件归档根目录，默认 ~/Desktop/files",
            )
            sub.add_argument("--full", action="store_true", help="重新核对全部选中课件")
        else:
            sub.add_argument(
                "--root",
                type=Path,
                help="指定后按学期和课程归档录像，默认直接保存到 ~/Downloads/",
            )
            sub.add_argument("--since", type=date.fromisoformat)
            sub.add_argument("--until", type=date.fromisoformat)
            sub.add_argument("--all", action="store_true", help="明确选择本学期全部课程")

    args = parser.parse_args()
    if args.job == "homework":
        if args.apply and not (args.id and args.dir):
            parser.error("手动下载作业附件需同时指定 --id 和 --dir")
        if args.file is not None and not (args.source == "content" and args.id and args.file):
            parser.error("--file 需要 --source content、--id 和非空文件名")
        return args
    if args.job == "alerts":
        return args
    if args.limit is not None and args.limit < 1:
        parser.error("--limit 必须为正整数")
    if args.job == "videos":
        if args.since and args.until and args.since > args.until:
            parser.error("--since 不能晚于 --until")
        if args.apply and not (args.course or args.id or args.all):
            parser.error("下载录像时需明确 --course、--id 或 --all")
    return args


def select_items(args: argparse.Namespace) -> list[Item]:
    """Select IDs, exact titles and inclusive dates in the current term.

    Args:
        args: Validated command-line options.

    Returns:
        Selected entries, newest recordings first.
    """
    videos = args.job == "videos"
    items = parse_catalog(run_cli("v" if videos else "cc", "ls"), videos)
    if args.course:
        if set(args.course) - {item.course for item in items}:
            raise SyncError("部分指定课程没有匹配的可下载条目，请先预览列表核对名称")
        items = [item for item in items if item.course in args.course]
    if videos:
        if args.since:
            items = [item for item in items if item.day >= args.since.isoformat()]
        if args.until:
            items = [item for item in items if item.day <= args.until.isoformat()]
        items.sort(key=lambda item: item.day, reverse=True)
    if args.id:
        if set(args.id) - {item.key for item in items}:
            raise SyncError("所选范围内找不到部分 ID")
        items = [item for item in items if item.key in args.id]
    return items


def execute(args: argparse.Namespace) -> dict:
    """Open a task journal and run the chosen operation.

    Args:
        args: Validated options including state and output paths.

    Returns:
        JSON-compatible report without credentials.
    """
    if args.job == "alerts":
        location = args.state_dir.expanduser().resolve()
        with journal(location, "alerts", args.apply) as state:
            return check_alerts(state, args.apply, args.cache_policy)

    if not args.apply:
        return run_downloads(args)

    report: dict | None = None
    try:
        with download_cache():
            report = run_downloads(args)
    except OSError as error:
        if report is None:
            raise
        report.setdefault("cache_cleanup_failed", []).append(
            {"id": "batch", "reason": type(error).__name__}
        )
        report["batch_cache_cleaned"] = False
    else:
        report["batch_cache_cleaned"] = True
    return report


def run_downloads(args: argparse.Namespace) -> dict:
    """Preview or apply a download job in its active pku3b cache.

    Args:
        args: Validated material, video or homework options.

    Returns:
        JSON-compatible result, including any per-recording cleanup failures.
    """
    if args.job == "homework":
        return handle_homework(args)

    location = args.state_dir.expanduser().resolve()
    use_downloads = args.job == "videos" and args.root is None
    root = Path.home() / "Downloads" if use_downloads else args.root.expanduser()
    root = root.resolve()

    # Explicit --root ~/Downloads uses the course hierarchy and needs its own journal.
    job = "videos-downloads" if use_downloads else args.job
    suffix = hashlib.sha256(os.fsencode(root)).hexdigest()[:16]
    with journal(location, f"{job}-{suffix}", args.apply) as state:
        archive = Archive(
            root=root,
            state=state,
            full=getattr(args, "full", False),
            use_downloads=use_downloads,
        )
        return archive.sync(select_items(args), args.apply, args.limit)


def main() -> int:
    """Run one job with private file permissions. Returns the process exit code."""
    os.umask(0o077)
    args = arguments()
    try:
        report = execute(args)
    except (SyncError, OSError, ValueError, KeyError, TypeError) as error:
        reason = str(error) if isinstance(error, SyncError) else type(error).__name__
        display({"job": args.job, "error": reason})
        return 1
    display({"job": args.job, "apply": args.apply, **report})
    if report.get("failed") or report.get("unparsed_deadlines"):
        return 1
    if args.apply and report.get("bark_configured") is False:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
