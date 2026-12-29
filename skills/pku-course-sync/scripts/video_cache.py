"""Remove only the HLS artifacts of a completed pku3b recording."""

from __future__ import annotations

import os
import re
import sys
from contextlib import ExitStack
from pathlib import Path


def cache_root() -> Path:
    """Return pku3b's configured or platform-specific cache directory.

    Returns:
        The same path used by pku3b on macOS and Linux, without creating it.

    Raises:
        ValueError: If the platform has no known default.
    """
    override = os.environ.get("PKU3B_CACHE_DIR")
    if override:
        return Path(override)
    if sys.platform == "darwin":
        return Path.home() / "Library/Caches/org.sshwy.pku3b"
    if sys.platform.startswith("linux"):
        base = Path(os.environ.get("XDG_CACHE_HOME", ""))
        if not base.is_absolute():
            base = Path.home() / ".cache"
        return base / "pku3b"
    raise ValueError("无法确定当前系统的 pku3b 缓存目录")


def _open_directory(stack: ExitStack, name: Path | str, parent: int | None = None) -> int:
    """Pin a directory for relative operations without following symlinks.

    Args:
        stack: Owns the open descriptors until cleanup finishes.
        name: Cache root or one validated path component.
        parent: Optional descriptor of the parent directory.

    Returns:
        An open directory descriptor.
    """
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open(name, flags, dir_fd=parent)
    stack.callback(os.close, descriptor)
    return descriptor


def clear_video_cache(video_id: str, directory: Path | None = None) -> bool:
    """Remove regular HLS files for one successfully archived recording.

    Args:
        video_id: The lowercase hexadecimal ID returned by pku3b.
        directory: Private cache of this recording, or the legacy default.

    Returns:
        True if cache files were removed. Direct MP4 downloads have no HLS cache.

    Raises:
        ValueError: If the identifier is unsafe or the platform is unsupported.
        OSError: If a directory is redirected or cleanup fails.
    """
    if not re.fullmatch(r"[a-f0-9]{1,16}", video_id):
        raise ValueError("录像 ID 必须是 1 至 16 位小写十六进制字符串")

    with ExitStack() as stack:
        try:
            root = _open_directory(stack, directory or cache_root())
            parent = _open_directory(stack, "video_download", root)
            folder = _open_directory(stack, video_id, parent)
        except FileNotFoundError:
            return False

        # pku3b stores merged.ts alongside individual TS segments. Never recurse.
        with os.scandir(folder) as entries:
            names = [
                entry.name
                for entry in entries
                if (
                    entry.name.endswith(".ts")
                    or entry.name == "playlist.m3u8"
                    or (directory is not None and re.fullmatch(r".+\.\d+\.tmp", entry.name))
                )
                and entry.is_file(follow_symlinks=False)
            ]
        for name in names:
            os.unlink(name, dir_fd=folder)
        if not os.listdir(folder):
            os.rmdir(video_id, dir_fd=parent)
        if directory is not None and not os.listdir(parent):
            os.rmdir("video_download", dir_fd=root)
        return bool(names)
