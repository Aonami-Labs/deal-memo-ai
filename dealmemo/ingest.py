"""Normalise messy deal artefacts into a flat list of Evidence chunks.

Every chunk carries its source file and a precise locator (page / slide / cell)
so that any fact or claim derived later can cite exactly where it came from.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path

SUPPORTED_SUFFIXES = {".pdf", ".pptx", ".xlsx", ".csv", ".txt", ".md"}

# A page with fewer than this many extractable characters is treated as scanned.
_SCANNED_PAGE_MIN_CHARS = 20


@dataclass
class Evidence:
    """One citable chunk of source material."""

    source_file: str  # base name of the file it came from
    locator: str  # "p.4", "slide 7", "Sheet1!rows 2-40", "lines 1-12"
    kind: str  # pdf | pptx | xlsx | csv | text
    text: str
    needs_ocr: bool = False  # true for scanned PDF pages with no text layer

    def to_dict(self) -> dict:
        return asdict(self)


def ingest_path(path: str | Path) -> list[Evidence]:
    """Ingest a folder (recursively) or a single file into Evidence chunks."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Path not found: {p}")

    if p.is_dir():
        files = sorted(
            f
            for f in p.rglob("*")
            if f.is_file() and f.suffix.lower() in SUPPORTED_SUFFIXES
        )
        if not files:
            raise ValueError(f"No supported files found in {p}")
    else:
        files = [p]

    evidence: list[Evidence] = []
    for f in files:
        evidence.extend(ingest_file(f))
    return evidence


def ingest_file(path: str | Path) -> list[Evidence]:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".pdf":
        return _ingest_pdf(p)
    if suffix == ".pptx":
        return _ingest_pptx(p)
    if suffix == ".xlsx":
        return _ingest_xlsx(p)
    if suffix == ".csv":
        return _ingest_csv(p)
    if suffix in (".txt", ".md"):
        return _ingest_text(p)
    raise ValueError(f"Unsupported file type: {p.suffix} ({p.name})")


def _ingest_pdf(p: Path) -> list[Evidence]:
    from pypdf import PdfReader

    reader = PdfReader(str(p))
    out: list[Evidence] = []
    for i, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if len(text) < _SCANNED_PAGE_MIN_CHARS:
            out.append(
                Evidence(
                    source_file=p.name,
                    locator=f"p.{i}",
                    kind="pdf",
                    text="[scanned page — no extractable text layer; OCR not run in v0]",
                    needs_ocr=True,
                )
            )
        else:
            out.append(
                Evidence(source_file=p.name, locator=f"p.{i}", kind="pdf", text=text)
            )
    return out


def _ingest_pptx(p: Path) -> list[Evidence]:
    from pptx import Presentation

    prs = Presentation(str(p))
    out: list[Evidence] = []
    for i, slide in enumerate(prs.slides, start=1):
        parts: list[str] = []
        title = None
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            txt = shape.text_frame.text.strip()
            if not txt:
                continue
            if title is None and shape == slide.shapes.title:
                title = txt
            parts.append(txt)
        # Speaker notes
        notes = ""
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()

        body = "\n".join(parts)
        if title:
            body = f"# {title}\n{body}"
        if notes:
            body = f"{body}\n[notes] {notes}"
        if body.strip():
            out.append(
                Evidence(
                    source_file=p.name, locator=f"slide {i}", kind="pptx", text=body
                )
            )
    return out


def _ingest_xlsx(p: Path) -> list[Evidence]:
    from openpyxl import load_workbook

    wb = load_workbook(str(p), data_only=True, read_only=True)
    out: list[Evidence] = []
    for ws in wb.worksheets:
        lines: list[str] = []
        max_row = 0
        for row in ws.iter_rows():
            cells = []
            for cell in row:
                if cell.value is None:
                    continue
                cells.append(f"{cell.coordinate}={cell.value}")
            if cells:
                max_row = max(max_row, row[0].row)
                lines.append("  ".join(cells))
        if lines:
            out.append(
                Evidence(
                    source_file=p.name,
                    locator=f"{ws.title}!rows 1-{max_row}",
                    kind="xlsx",
                    text="\n".join(lines),
                )
            )
    wb.close()
    return out


def _ingest_csv(p: Path) -> list[Evidence]:
    import pandas as pd

    df = pd.read_csv(p, dtype=str, keep_default_na=False)
    # Render as labelled cells so figures keep a column reference.
    lines: list[str] = ["  ".join(str(c) for c in df.columns)]
    for _, row in df.iterrows():
        lines.append("  ".join(f"{col}={row[col]}" for col in df.columns if row[col] != ""))
    out_text = "\n".join(lines)
    return [
        Evidence(
            source_file=p.name,
            locator=f"rows 1-{len(df)}",
            kind="csv",
            text=out_text,
        )
    ]


def _ingest_text(p: Path) -> list[Evidence]:
    raw = p.read_text(encoding="utf-8", errors="replace")
    lines = raw.splitlines()
    n = len(lines)
    return [
        Evidence(
            source_file=p.name,
            locator=f"lines 1-{max(n, 1)}",
            kind="text",
            text=raw.strip(),
        )
    ]


def ingest_summary(evidence: list[Evidence]) -> dict:
    """Small summary for CLI / API display."""
    by_file: dict[str, dict] = {}
    for e in evidence:
        rec = by_file.setdefault(
            e.source_file, {"kind": e.kind, "chunks": 0, "needs_ocr": 0}
        )
        rec["chunks"] += 1
        if e.needs_ocr:
            rec["needs_ocr"] += 1
    return {
        "files": len(by_file),
        "chunks": len(evidence),
        "needs_ocr": sum(1 for e in evidence if e.needs_ocr),
        "by_file": by_file,
    }
