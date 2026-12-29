"""Non-destructive archival of materials and recordings from pku3b."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import unicodedata
import zipfile
from contextlib import nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from download_cache import recording_cache
from state import State
from teaching import EXCLUDE, Item, SyncError, executable, run_cli

MATERIAL_FOLDERS = ("slides", "lecture notes", "course_materials", "课件", "讲义")
VIDEO_FOLDERS = ("videos", "video", "录像", "课程录像", "回放")
MATERIAL_TYPES = {".pdf", ".pptx", ".ppt", ".doc", ".docx", ".ipynb"}


def clean_name(value: str) -> str:
    """Normalize an untrusted path component while preserving lecture numbers.

    Args:
        value: Course name or filename stem.

    Returns:
        Single non-hidden component bounded in UTF-8 bytes.
    """
    text = unicodedata.normalize("NFC", value)
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f\x7f]', "_", text)
    text = " ".join(text.split()).strip(" .")
    if not text:
        raise SyncError("空文件名或不安全的目录名")
    return text.encode()[:200].decode(errors="ignore").rstrip(" .")


def digest(path: Path) -> str:
    """Calculate a bounded-memory file checksum.

    Args:
        path: Local regular file.

    Returns:
        Hex SHA-256 digest.
    """
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def valid_pdf(path: Path) -> bool:
    """Check PDF framing, without rendering user content.

    Args:
        path: Candidate PDF file.

    Returns:
        True if header and end marker are present.
    """
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as stream:
        header = stream.read(8)
        stream.seek(max(0, path.stat().st_size - 2048))
        return header.startswith(b"%PDF-") and b"%%EOF" in stream.read()


def validate(path: Path) -> None:
    """Reject empty files, HTML error pages and broken PDF/OOXML/MP4 containers.

    Args:
        path: One file from a private download directory.

    Returns:
        None. Invalid data raises SyncError.
    """
    suffix = path.suffix.lower()
    with path.open("rb") as stream:
        prefix = stream.read(256).lstrip().lower()
    if not prefix or prefix.startswith((b"<!doctype html", b"<html")):
        raise SyncError("下载结果为空或为网页")
    if suffix == ".pdf" and not valid_pdf(path):
        raise SyncError("PDF 校验失败")
    if suffix in {".pptx", ".docx"}:
        target = "ppt/presentation.xml" if suffix == ".pptx" else "word/document.xml"
        with zipfile.ZipFile(path) as package:
            if target not in package.namelist():
                raise SyncError("Office 文件结构不完整")
    if suffix == ".mp4" and prefix[4:8] != b"ftyp":
        raise SyncError("MP4 校验失败")


def convert(source: Path, temp: Path) -> Path:
    """Run an isolated LibreOffice conversion and check the output.

    Args:
        source: A downloaded PPTX file.
        temp: Private scratch directory for this conversion.

    Returns:
        Temporary PDF, ready for publication.
    """
    result = subprocess.run(
        [
            executable("soffice"),
            f"-env:UserInstallation={(temp / 'profile').as_uri()}",
            "--headless", "--norestore", "--convert-to", "pdf",
            "--outdir", str(temp), str(source),
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=240,
    )
    pdf = temp / source.with_suffix(".pdf").name
    if result.returncode or not valid_pdf(pdf):
        raise SyncError("PPTX 转换失败，原件已保留，下次重试")
    return pdf


def publish(source: Path, destination: Path, *, keep_names: bool = False) -> Path:
    """Reuse identical files, otherwise publish without replacing any name.

    Args:
        source: Staged file on the destination filesystem.
        destination: Preferred cleaned filename.
        keep_names: Only compare the target name and its numbered alternatives.

    Returns:
        Existing or newly linked path. The staging link is removed by its owner.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Avoid scanning unrelated files in shared directories such as Downloads.
    candidates = () if keep_names else destination.parent.iterdir()
    matching_sizes = [
        candidate for candidate in candidates
        if not candidate.is_symlink() and candidate.is_file()
        and candidate.suffix.lower() == destination.suffix.lower()
        and candidate.stat().st_size == source.stat().st_size
        and candidate.parent != source.parent
    ]
    if matching_sizes:
        checksum = digest(source)
        for existing in matching_sizes:
            if digest(existing) == checksum:
                return existing

    path = destination
    number = 1
    while True:
        try:
            os.link(source, path)
            return path
        except FileExistsError:
            if keep_names and not path.is_symlink() and path.is_file():
                if path.stat().st_size == source.stat().st_size and digest(path) == digest(source):
                    return path
            number += 1
            path = destination.with_stem(f"{destination.stem}_{number}")


def folder_for(root: Path, item: Item) -> Path:
    """Resolve the semester, course and existing local naming convention.

    Args:
        root: Absolute archive root.
        item: Material or recording with academic term.

    Returns:
        Destination without creating anything or following links outside the tree.
    """
    course = root / clean_name(item.term) / clean_name(item.course)
    names = VIDEO_FOLDERS if item.day else MATERIAL_FOLDERS
    folder = next((course / name for name in names if (course / name).is_dir()), course / names[0])
    for component in (course.parent, course, folder, folder / "PDF"):
        if component.is_symlink():
            raise SyncError("归档目录是符号链接，请核对目录")
    return folder


def material_name(source: Path, item: Item) -> str:
    """Replace generic single-file names with the lesson title.

    Args:
        source: Original staged file.
        item: Parent catalog entry carrying the teacher's title.

    Returns:
        A sanitized basename retaining the format and meaningful names.
    """
    stem = clean_name(source.stem)
    generic = r"file|download|slides?|attachment|课件|附件|文档|[0-9]+|[a-f0-9]{24,}"
    if item.count == 1 and re.fullmatch(generic, stem, re.I):
        stem = clean_name(item.title)
        if stem.lower().endswith(source.suffix.lower()):
            stem = Path(stem).stem
    return f"{stem}{source.suffix.lower()}"


def save_material(source: Path, folder: Path, item: Item) -> list[Path]:
    """Preserve originals and use an existing PDF subfolder when available.

    Args:
        source: Staged, validated course file.
        folder: Course-specific materials directory.
        item: Parent entry for descriptive renaming.

    Returns:
        All original and converted files associated with this source.
    """
    suffix = source.suffix.lower()
    original = publish(source, folder / material_name(source, item))
    if suffix != ".pptx":
        return [original]

    pdf_dir = folder / "PDF" if (folder / "PDF").is_dir() else folder
    target = pdf_dir / f"{original.stem}.pdf"
    if valid_pdf(target) and target.stat().st_mtime_ns >= original.stat().st_mtime_ns:
        return [original, target]

    with TemporaryDirectory(dir=source.parent) as work:
        pdf = convert(source, Path(work))
        return [original, publish(pdf, target)]


def download_item(
    item: Item,
    folder: Path,
    *,
    use_downloads: bool = False,
) -> list[Path]:
    """Stage one CLI download separately so a partial failure cannot replace files.

    Args:
        item: Catalog entry selected by ID.
        folder: Final path for the course's files.
        use_downloads: Limit video deduplication to matching names in Downloads.

    Returns:
        Files to record as complete. A filtered entry may have no allowed files.
    """
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".pku-", dir=folder) as work:
        stage = Path(work)
        skipped = 0
        if item.day:
            run_cli(
                "v",
                "down",
                item.key,
                "-o",
                str(stage),
                timeout=14400,
            )
        else:
            # Apply the same filter before any file bytes are requested, even
            # for a lesson that also contains an assignment attachment.
            extensions = "|".join(sorted(ext[1:] for ext in MATERIAL_TYPES))
            result = run_cli(
                "cc",
                "down",
                item.key,
                "--include-file",
                rf"(?i)\.({extensions})$",
                "--exclude-file",
                "(?i)" + EXCLUDE.pattern,
                "-o",
                str(stage),
                timeout=900,
            )
            match = re.search(r"^Filtered files: (\d+)\s*\Z", result, re.M)
            if not match:
                raise SyncError("未收到文件过滤结果，请检查 pku3b 版本")
            skipped = int(match[1])
        files = [p for p in stage.iterdir() if p.is_file() and not p.is_symlink()]
        if len(files) + skipped != item.count:
            raise SyncError("下载文件数和列表不符，未标记为成功")
        if item.day:
            source = files[0]
            if source.suffix.lower() != ".mp4":
                raise SyncError("回放没有生成 MP4")
            validate(source)
            name = f"{clean_name(item.course)}_{item.day}.mp4"
            return [publish(source, folder / name, keep_names=use_downloads)]

        saved: list[Path] = []
        for source in files:
            if source.suffix.lower() not in MATERIAL_TYPES or EXCLUDE.search(source.stem):
                continue
            validate(source)
            saved.extend(save_material(source, folder, item))
        return saved


@dataclass
class Archive:
    """Compare visible metadata with completed local files and checkpoint each item."""

    root: Path
    state: State
    full: bool = False
    failures: list[dict[str, str]] = field(default_factory=list)
    use_downloads: bool = field(default=False, kw_only=True)

    def destination(self, item: Item) -> Path:
        """Return the same folder for previews, file checks and downloads.

        Args:
            item: Recording or course material to place.

        Returns:
            The Downloads folder for default recordings, otherwise a course folder.
        """
        if self.use_downloads and item.day:
            return self.root
        return folder_for(self.root, item)

    def current(self, item: Item) -> bool:
        """Detect changed titles, attachment counts, missing or edited files.

        Args:
            item: The latest remote entry.

        Returns:
            True if all expected local artifacts still match the journal.
        """
        record = self.state.data.get(item.key)
        if self.full or not record or record["signature"] != item.signature:
            return False
        if record["folder"] != str(self.destination(item)):
            return False
        for filename, size, modified in record["files"]:
            path = Path(filename)
            if path.is_symlink() or not path.is_file():
                return False
            info = path.stat()
            if (info.st_size, info.st_mtime_ns) != (size, modified):
                return False
        return True

    def archive_item(self, item: Item) -> bool:
        """Verify and checkpoint one item before allowing cache removal.

        Args:
            item: Course entry selected by the current download plan.

        Returns:
            Whether at least one file was saved or reused.
        """
        folder = self.destination(item)
        paths = download_item(item, folder, use_downloads=self.use_downloads)
        previous = self.state.data.get(item.key)
        self.state.data[item.key] = {
            "signature": item.signature,
            "folder": str(folder),
            "files": [
                [str(path), path.stat().st_size, path.stat().st_mtime_ns]
                for path in paths
            ],
        }
        try:
            self.state.save()
        except OSError:
            # Do not let a later item accidentally commit this failed checkpoint.
            if previous is None:
                del self.state.data[item.key]
            else:
                self.state.data[item.key] = previous
            raise
        return bool(paths)

    def sync(self, items: list[Item], apply: bool, limit: int | None) -> dict:
        """Preview or archive selected items, isolating individual failures.

        Args:
            items: Filtered course entries.
            apply: Allow downloads and journal writes.
            limit: Optional maximum number of pending downloads.

        Returns:
            Machine-readable counts, errors and planned or completed operations.
        """
        self.failures = []
        pending = [item for item in items if not self.current(item)]
        jobs = pending[:limit]
        report = {
            "mode": "full" if self.full or not self.state.data else "incremental",
            "selected": len(items),
            "current": len(items) - len(pending),
            "pending": len(pending),
            "planned": len(jobs),
            "archived": 0,
            "filtered": 0,
            "failed": self.failures,
        }
        if not apply:
            report["plan"] = [
                {
                    "id": item.key,
                    "course": item.course,
                    "title": item.title,
                    "date": item.day,
                    "folder": str(self.destination(item)),
                }
                for item in jobs
            ]
            return report

        if jobs and jobs[0].day:
            report["cache_cleaned"] = 0
            report["cache_cleanup_failed"] = []
        elif jobs:
            help_text = run_cli("cc", "down", "--help")
            if not all(flag in help_text for flag in ("--include-file", "--exclude-file")):
                raise SyncError("缺少附件过滤支持，请安装 maozy-leo/pku3b 分支版本")

        for item in jobs:
            completed = False
            try:
                scope = recording_cache(item.key) if item.day else nullcontext()
                with scope as cache:
                    saved = self.archive_item(item)
                    report["archived" if saved else "filtered"] += 1
                    completed = True
                    if cache is not None and saved and cache.clear():
                        report["cache_cleaned"] += 1
            except (SyncError, OSError, zipfile.BadZipFile, subprocess.TimeoutExpired) as error:
                if completed:
                    report["cache_cleanup_failed"].append(
                        {"id": item.key, "reason": type(error).__name__}
                    )
                    continue
                reason = str(error) if isinstance(error, SyncError) else type(error).__name__
                self.failures.append({"id": item.key, "reason": reason})
                if "限频" in reason or "交互登录" in reason or len(self.failures) >= 3:
                    break
        return report
