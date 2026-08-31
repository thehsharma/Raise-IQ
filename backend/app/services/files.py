"""Upload handling and text extraction (Modules C, S and T).

An upload endpoint is the most exposed part of any business application: it
accepts a file from outside and writes it to disk. Everything here exists to
make that safe.

Defences, in the order they are applied:

1. **Size limit** - checked against the bytes actually read, not the
   ``Content-Length`` header, which a client can lie about.
2. **Extension allow-list** - only the formats a customer enquiry can plausibly
   arrive in.
3. **Filename sanitising** - a name like ``../../etc/passwd`` must not be able
   to escape the upload directory.
4. **Content sniffing** - the first bytes of the file must match what the
   extension claims, so ``invoice.pdf`` cannot actually be an executable.
5. **Generated storage name** - the file is stored under a random name, so two
   customers uploading ``enquiry.pdf`` cannot overwrite each other.
"""

from __future__ import annotations

import csv
import io
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import InvalidInputError
from app.models.enums import RFQSource

#: Characters allowed to survive in a stored filename.
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")

#: Leading bytes that identify a format regardless of its extension.
_MAGIC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    ".pdf": (b"%PDF",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".webp": (b"RIFF",),
    # .xlsx is a zip archive underneath.
    ".xlsx": (b"PK\x03\x04",),
}

#: Which enquiry source each extension maps to.
_EXTENSION_SOURCE: dict[str, RFQSource] = {
    ".pdf": RFQSource.PDF,
    ".png": RFQSource.IMAGE,
    ".jpg": RFQSource.IMAGE,
    ".jpeg": RFQSource.IMAGE,
    ".webp": RFQSource.IMAGE,
    ".csv": RFQSource.SPREADSHEET,
    ".xlsx": RFQSource.SPREADSHEET,
    ".txt": RFQSource.TEXT,
}


@dataclass(frozen=True)
class StoredFile:
    """Where an accepted upload ended up, and what was read out of it."""

    original_filename: str
    stored_path: str
    extension: str
    size_bytes: int
    source_type: RFQSource
    extracted_text: str
    extraction_note: str | None = None


def sanitise_filename(filename: str) -> str:
    """Reduce a user-supplied filename to something safe to put on disk.

    ``Path(...).name`` drops any directory part, which defeats a path-traversal
    name such as ``../../etc/passwd``. What remains is stripped of anything
    outside a small safe character set.
    """
    bare = Path(filename or "").name
    cleaned = _SAFE_NAME.sub("_", bare).strip("._")
    return cleaned[:120] or "upload"


def validate_upload(filename: str, content: bytes) -> tuple[str, RFQSource]:
    """Check an upload is acceptable. Returns its extension and source type."""
    settings = get_settings()

    if not content:
        raise InvalidInputError("The uploaded file is empty.")

    if len(content) > settings.max_upload_bytes:
        limit_mb = settings.max_upload_bytes / (1024 * 1024)
        actual_mb = len(content) / (1024 * 1024)
        raise InvalidInputError(
            f"That file is {actual_mb:.1f} MB, which is over the {limit_mb:.0f} MB limit."
        )

    extension = Path(sanitise_filename(filename)).suffix.lower()
    if extension not in settings.allowed_upload_extensions:
        allowed = ", ".join(sorted(settings.allowed_upload_extensions))
        raise InvalidInputError(
            f"Files of type '{extension or 'unknown'}' cannot be uploaded. Allowed: {allowed}."
        )

    expected = _MAGIC_SIGNATURES.get(extension)
    if expected and not any(content.startswith(sig) for sig in expected):
        raise InvalidInputError(
            f"This file does not look like a real {extension} file. "
            "It may be corrupted, or renamed from another format."
        )

    return extension, _EXTENSION_SOURCE.get(extension, RFQSource.TEXT)


def store_upload(filename: str, content: bytes) -> StoredFile:
    """Validate an upload, write it to disk, and read any text out of it."""
    extension, source_type = validate_upload(filename, content)
    settings = get_settings()

    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)

    safe_original = sanitise_filename(filename)
    # A random prefix guarantees uniqueness without trusting the client's name.
    stored_name = f"{uuid.uuid4().hex}_{safe_original}"
    destination = upload_dir / stored_name
    destination.write_bytes(content)

    text, note = extract_text(content, extension)

    return StoredFile(
        original_filename=safe_original,
        stored_path=str(destination),
        extension=extension,
        size_bytes=len(content),
        source_type=source_type,
        extracted_text=text,
        extraction_note=note,
    )


def extract_text(content: bytes, extension: str) -> tuple[str, str | None]:
    """Pull readable text out of an uploaded file.

    Returns the text plus an optional note explaining any limitation, so the
    user is told *why* an enquiry came through empty rather than being left to
    guess.
    """
    if extension == ".txt":
        return content.decode("utf-8", errors="replace"), None

    if extension == ".pdf":
        return _extract_pdf_text(content)

    if extension == ".csv":
        return _extract_csv_text(content)

    if extension == ".xlsx":
        return _extract_xlsx_text(content)

    if extension in {".png", ".jpg", ".jpeg", ".webp"}:
        return (
            "",
            "This is an image. Reading text from a photo or screenshot needs a "
            "vision-capable model, so run AI extraction in live mode, or type "
            "the enquiry text in manually.",
        )

    return "", f"No text reader is available for {extension} files."


def _extract_pdf_text(content: bytes) -> tuple[str, str | None]:
    """Read a text-layer PDF.

    A scanned PDF is really a picture of a document and has no text layer at
    all, which is why the empty case gets its own explanation rather than
    silently returning nothing.
    """
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(pages).strip()
    except Exception as exc:  # noqa: BLE001 - any parser failure is user-facing
        return "", f"This PDF could not be read ({type(exc).__name__}). It may be damaged."

    if not text:
        return (
            "",
            "This PDF has no readable text layer - it is most likely a scan. "
            "Run AI extraction in live mode to read it, or type the enquiry in "
            "manually.",
        )
    return text, None


def _extract_csv_text(content: bytes) -> tuple[str, str | None]:
    """Flatten a CSV into readable lines the extractor can work with."""
    try:
        decoded = content.decode("utf-8", errors="replace")
        rows = list(csv.reader(io.StringIO(decoded)))
    except Exception as exc:  # noqa: BLE001
        return "", f"This CSV could not be read ({type(exc).__name__})."

    lines = [" | ".join(str(cell).strip() for cell in row if str(cell).strip()) for row in rows]
    return "\n".join(line for line in lines if line), None


def _extract_xlsx_text(content: bytes) -> tuple[str, str | None]:
    """Flatten the first worksheet of a spreadsheet into readable lines."""
    try:
        from openpyxl import load_workbook

        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        return "", f"This spreadsheet could not be read ({type(exc).__name__})."

    lines: list[str] = []
    for sheet in workbook.worksheets:
        lines.append(f"[Sheet: {sheet.title}]")
        for row in sheet.iter_rows(values_only=True):
            cells = [str(c).strip() for c in row if c is not None and str(c).strip()]
            if cells:
                lines.append(" | ".join(cells))
    workbook.close()
    return "\n".join(lines), None
