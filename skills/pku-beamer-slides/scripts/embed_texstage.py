"""Add TexStage speaker notes to a sibling copy of a compiled Beamer PDF."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

try:
    from pypdf import PdfReader, PdfWriter
    from pypdf.errors import PyPdfError
    from pypdf.generic import (
        DictionaryObject,
        NameObject,
        NumberObject,
        RectangleObject,
        TextStringObject,
    )
except ImportError as error:
    raise SystemExit(
        "TexStage notes require pypdf. Install 'pypdf>=6,<7' in a Python "
        "environment and set PYTHON to its interpreter."
    ) from error


NO_VIEW = 32


def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject duplicate JSON keys before an earlier page is silently lost.

    Args:
        pairs: Ordered key-value pairs for a single JSON object.

    Returns:
        A dictionary with distinct keys.
    """
    fields: dict[str, object] = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"Duplicate key {key!r} in the notes file.")
        fields[key] = value
    return fields


def read_notes(path: Path, page_count: int) -> list[str]:
    """Validate a TexStage export against the final physical PDF pages.

    Args:
        path: UTF-8 JSON file containing the zero-based notes mapping.
        page_count: Number of pages including transitions and overlays.

    Returns:
        Nonblank speaker texts in PDF order, with line breaks preserved.
    """
    document = json.loads(
        path.read_text(encoding="utf-8-sig"),
        object_pairs_hook=unique_fields,
    )
    notes = document.get("notes") if isinstance(document, dict) else None
    if not isinstance(notes, dict):
        raise ValueError(f"{path} must contain a 'notes' object.")

    expected = {str(index) for index in range(page_count)}
    if notes.keys() != expected:
        raise ValueError(
            f"{path} must cover {page_count} PDF pages (0-based). "
            f"Missing keys {sorted(expected - notes.keys())}, "
            f"unexpected keys {sorted(notes.keys() - expected)}."
        )

    texts: list[str] = []
    for index in range(page_count):
        text = notes[str(index)]
        if not isinstance(text, str) or not text.strip():
            raise ValueError(
                f"Expected a nonblank string for PDF page {index + 1} "
                f"(key '{index}'), got {text!r}."
            )
        texts.append(text)
    return texts


def speaker_annotation(text: str) -> DictionaryObject:
    """Build the hidden /Text annotation recognized by TexStage.

    Args:
        text: Spoken text for one physical page.

    Returns:
        A PDF annotation with the NoView flag and no printable appearance.
    """
    return DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Text"),
            NameObject("/Rect"): RectangleObject((0, 0, 24, 24)),
            NameObject("/F"): NumberObject(NO_VIEW),
            NameObject("/Contents"): TextStringObject(text),
        }
    )


def verify_copy(path: Path, texts: list[str]) -> None:
    """Read back every page before publishing the annotated copy.

    Args:
        path: Newly written temporary PDF.
        texts: Expected notes in physical page order.

    Returns:
        None. Raises ValueError on a page, flag or text mismatch.
    """
    pdf = PdfReader(path)
    if len(pdf.pages) != len(texts):
        raise ValueError(f"Expected {len(texts)} pages, got {len(pdf.pages)}.")

    for number, (page, text) in enumerate(zip(pdf.pages, texts), 1):
        annotations = (ref.get_object() for ref in page.annotations or [])
        notes = [item for item in annotations if item.get("/Subtype") == "/Text"]
        if len(notes) != 1:
            raise ValueError(
                f"Found {len(notes)} text annotations on page {number}. "
                "Use the original TeX output without existing notes."
            )
        if notes[0].get("/F") != NO_VIEW or notes[0].get("/Contents") != text:
            raise ValueError(f"TexStage note verification failed on page {number}.")


def embed_notes(pdf_path: Path, notes_path: Path) -> Path:
    """Write a verified sibling PDF without modifying the TeX output.

    Args:
        pdf_path: Compiled source PDF.
        notes_path: TexStage notes in JSON format.

    Returns:
        Path to the annotated PDF named <stem>-texstage.pdf.
    """
    source = PdfReader(pdf_path)
    texts = read_notes(notes_path, len(source.pages))
    # Cloning the document keeps Beamer's named destinations and navigation.
    writer = PdfWriter(clone_from=source)
    for index, text in enumerate(texts):
        writer.add_annotation(index, speaker_annotation(text))

    output = pdf_path.with_name(f"{pdf_path.stem}-texstage.pdf")
    with TemporaryDirectory(dir=output.parent) as staging:
        temporary = Path(staging) / output.name
        writer.write(temporary)
        verify_copy(temporary, texts)
        temporary.replace(output)
    return output


def main() -> None:
    """Build a TexStage copy from the two command-line paths.

    Returns:
        None. Prints the verified output path or exits with a diagnostic.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("notes", type=Path)
    args = parser.parse_args()
    try:
        output = embed_notes(args.pdf, args.notes)
    except (OSError, ValueError, PyPdfError) as error:
        parser.error(str(error))
    print(output.absolute())


if __name__ == "__main__":
    main()
