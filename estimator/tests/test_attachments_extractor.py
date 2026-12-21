import pytest

from app.attachments import AttachmentError, extract_attachment, render_attachments
from tests.conftest import make_docx, make_pdf


def test_extracts_text_from_pdf():
    attachment = extract_attachment("spec.pdf", make_pdf("Mobile app with offline mode."))
    assert "offline mode" in attachment.text


def test_extracts_text_from_docx():
    attachment = extract_attachment("proposal.docx", make_docx("Previous proposal: 12 weeks."))
    assert attachment.text == "Previous proposal: 12 weeks."


def test_rejects_unsupported_extension():
    with pytest.raises(AttachmentError, match="unsupported"):
        extract_attachment("diagram.png", b"\x89PNG")


def test_rejects_broken_pdf():
    with pytest.raises(AttachmentError, match="invalid PDF"):
        extract_attachment("broken.pdf", b"not a pdf at all")


def test_render_uses_a_clear_separator():
    attachment = extract_attachment("a.docx", make_docx("Hello"))
    assert render_attachments([attachment]) == "--- attachment: a.docx ---\nHello"
