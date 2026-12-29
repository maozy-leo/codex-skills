"""Isolate pku3b download caches from other tasks and reusable login sessions."""

from __future__ import annotations

import fcntl
import os
import re
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterator

from video_cache import cache_root, clear_video_cache

ACTIVE_CACHE: ContextVar[Path | None] = ContextVar("pku3b_cache", default=None)
SESSION = re.compile(r"ua-(?:[a-z0-9_-]|%[0-9A-F]{2})+\.json")
CATALOG = re.compile(r"with_cache-[a-f0-9]{1,16}")
RAW_BYTES = re.compile(r"with_cache_bytes-[a-f0-9]{1,16}(?:\.tmp-\d+-\d+)?")
SEGMENT = re.compile(r"(?!merged\.ts$).+\.ts")


def _link_files(source: Path, target: Path, pattern: re.Pattern[str]) -> None:
    """Share regular cache files without reading or overwriting their contents.

    Args:
        source: Directory containing the original entries.
        target: Private directory on the same filesystem, or the session store.
        pattern: Exact filenames permitted for this operation.

    Returns:
        None. Existing target files are preserved.
    """
    with os.scandir(source) as entries:
        for entry in entries:
            if not pattern.fullmatch(entry.name) or not entry.is_file(follow_symlinks=False):
                continue
            try:
                os.link(entry.path, target / entry.name, follow_symlinks=False)
            except FileExistsError:
                if (target / entry.name).is_symlink():
                    raise OSError("缓存文件不能是符号链接") from None


@contextmanager
def download_cache() -> Iterator[Path]:
    """Give an applied download batch its own list cache and reuse saved logins.

    Returns:
        A private local cache shared by list and download commands in this batch.
    """
    root = cache_root().absolute()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink():
        raise ValueError("pku3b 缓存目录不能是符号链接")

    with TemporaryDirectory(prefix=".course-sync-", dir=root) as directory:
        batch = Path(directory)
        _link_files(root, batch, SESSION)
        token = ACTIVE_CACHE.set(batch)
        try:
            yield batch
        finally:
            ACTIVE_CACHE.reset(token)
            # A first successful login can create a new session during listing.
            _link_files(batch, root, SESSION)


def _clear_matching(folder: int, pattern: re.Pattern[str]) -> bool:
    """Remove only matching regular files from an open directory.

    Args:
        folder: Pinned directory descriptor.
        pattern: Complete pku3b cache name for this file category.

    Returns:
        Whether any file was unlinked.
    """
    with os.scandir(folder) as entries:
        names = [
            entry.name
            for entry in entries
            if pattern.fullmatch(entry.name) and entry.is_file(follow_symlinks=False)
        ]
    for name in names:
        os.unlink(name, dir_fd=folder)
    return bool(names)


def _resume_segments(root: Path, folder: Path, video_id: str) -> os.stat_result | None:
    """Reuse segments from before per-recording cache isolation.

    Args:
        root: Shared pku3b cache root.
        folder: Private recording cache.
        video_id: Validated recording ID.

    Returns:
        Original directory metadata, used to detect a concurrent legacy download.
    """
    legacy = root / "video_download" / video_id
    if legacy.parent.is_symlink():
        raise OSError("录像缓存目录不能是符号链接")
    try:
        original = legacy.lstat()
    except FileNotFoundError:
        return None
    if legacy.is_symlink() or not legacy.is_dir():
        return original
    segments = folder / "video_download" / video_id
    segments.mkdir(mode=0o700, parents=True, exist_ok=True)
    _link_files(legacy, segments, SEGMENT)
    return original


@dataclass(frozen=True)
class RecordingCache:
    """An active recording cache whose directory lock is held by recording_cache."""

    video_id: str
    folder: Path
    descriptor: int
    legacy: os.stat_result | None

    def clear(self) -> bool:
        """Remove this recording's caches once its journal has been committed.

        Returns:
            Whether any raw segments or HLS artifacts were removed.

        Raises:
            OSError: A cache directory changed or could not be safely cleaned.
        """
        if not os.path.samestat(os.fstat(self.descriptor), self.folder.lstat()):
            raise OSError("录像缓存目录已变化")
        raw = _clear_matching(self.descriptor, RAW_BYTES)
        hls = clear_video_cache(self.video_id, self.folder)
        if self.legacy is None:
            return raw or hls

        # A standalone pku3b download does not participate in our directory lock.
        path = self.folder.parent / "video_download" / self.video_id
        current = path.lstat()
        if (
            not os.path.samestat(current, self.legacy)
            or current.st_mtime_ns != self.legacy.st_mtime_ns
        ):
            raise OSError("旧版录像缓存正在变化，已保留")
        legacy = clear_video_cache(self.video_id)
        return raw or hls or legacy


@contextmanager
def recording_cache(video_id: str) -> Iterator[RecordingCache]:
    """Keep raw segments isolated by recording ID across interrupted attempts.

    Args:
        video_id: Validated hexadecimal pku3b recording identifier.

    Returns:
        A locked cache that can be cleared after a successful checkpoint.
    """
    if not re.fullmatch(r"[a-f0-9]{1,16}", video_id):
        raise ValueError("无效的录像 ID")

    root = cache_root().absolute()
    if root.is_symlink():
        raise OSError("pku3b 缓存目录不能是符号链接")
    batch = ACTIVE_CACHE.get()
    folder = root / f".course-sync-video-{video_id}"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with ExitStack() as stack:
        descriptor = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        stack.callback(os.close, descriptor)
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Directory locks also cover attempts using different archive roots.
        info = os.fstat(descriptor)
        if not os.path.samestat(info, folder.lstat()):
            raise OSError("录像缓存目录已变化")
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise PermissionError("录像缓存目录必须由当前用户独占写入")
        for component in (folder / "video_download", folder / "video_download" / video_id):
            if component.is_symlink():
                raise OSError("录像缓存目录不能是符号链接")

        # A previous crash can leave stale catalog links in the resume directory.
        _clear_matching(descriptor, CATALOG)
        _clear_matching(descriptor, SESSION)
        legacy = _resume_segments(root, folder, video_id)
        token = ACTIVE_CACHE.set(folder)
        try:
            _link_files(batch or root, folder, SESSION)
            if batch is not None:
                _link_files(batch, folder, CATALOG)
            yield RecordingCache(
                video_id=video_id,
                folder=folder,
                descriptor=descriptor,
                legacy=legacy,
            )
        finally:
            ACTIVE_CACHE.reset(token)
            _clear_matching(descriptor, SESSION)
            _clear_matching(descriptor, CATALOG)
            if not os.listdir(descriptor) and os.path.samestat(info, folder.lstat()):
                folder.rmdir()
