from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePath

from docx import Document
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_ATTACHMENT_CHARS = 30_000
SUPPORTED_EXTENSIONS = {".pdf", ".docx"}


class AttachmentError(ValueError):
    def __init__(self, filename: str, reason: str) -> None:
        super().__init__(f"{filename}: {reason}")
        self.filename = filename
        self.reason = reason


@dataclass(frozen=True)
class ExtractedAttachment:
    filename: str
    text: str
    truncated: bool = False


def extract_attachment(filename: str, data: bytes) -> ExtractedAttachment:
    extension = PurePath(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise AttachmentError(filename, f"unsupported type {extension or '(none)'}")
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise AttachmentError(filename, "file too large")
    if not data:
        raise AttachmentError(filename, "empty file")

    text = _extract_pdf(filename, data) if extension == ".pdf" else _extract_docx(filename, data)
    text = text.strip()
    if not text:
        raise AttachmentError(filename, "no extractable text (scanned document?)")

    truncated = len(text) > MAX_ATTACHMENT_CHARS
    return ExtractedAttachment(
        filename=filename, text=text[:MAX_ATTACHMENT_CHARS], truncated=truncated
    )


def _extract_pdf(filename: str, data: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except PdfReadError as exc:
        raise AttachmentError(filename, "invalid PDF") from exc


def _extract_docx(filename: str, data: bytes) -> str:
    try:
        document = Document(BytesIO(data))
    except Exception as exc:
        raise AttachmentError(filename, "invalid Word document") from exc
    paragraphs = [p.text for p in document.paragraphs]
    cells = [cell.text for table in document.tables for row in table.rows for cell in row.cells]
    return "\n".join([*paragraphs, *cells])


def render_attachments(attachments: list[ExtractedAttachment]) -> str:
    blocks = []
    for attachment in attachments:
        suffix = "\n[truncated]" if attachment.truncated else ""
        blocks.append(f"--- attachment: {attachment.filename} ---\n{attachment.text}{suffix}")
    return "\n\n".join(blocks)
