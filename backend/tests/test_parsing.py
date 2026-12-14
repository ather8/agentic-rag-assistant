import pytest

from app.parsing import NoTextError, ParseError, UnsupportedFileType, parse_document


def make_pdf(pages: list[str]) -> bytes:
    """Build a minimal valid PDF with one line of Helvetica text per page (ASCII only)."""
    objects: list[bytes] = []
    n = len(pages)
    # object ids: 1 catalog, 2 page tree, 3 font, then (page, content) pairs
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n))
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {n} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, text in enumerate(pages):
        content_id = 5 + 2 * i
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
            ).encode()
        )
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode() if text else b""
        objects.append(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
        )
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    ).encode()
    return bytes(out)


def test_txt_returns_single_page_without_number():
    assert parse_document("notes.txt", b"Hello world") == [(None, "Hello world")]


def test_markdown_is_treated_as_text():
    assert parse_document("README.MD", b"# Title\n\nBody") == [(None, "# Title\n\nBody")]


def test_arabic_utf8_text_roundtrips():
    text = "القاهرة هي عاصمة مصر."
    assert parse_document("a.txt", text.encode("utf-8")) == [(None, text)]


def test_utf8_bom_is_stripped():
    assert parse_document("a.txt", b"\xef\xbb\xbfHello") == [(None, "Hello")]


def test_non_utf8_text_gives_clear_error():
    with pytest.raises(ParseError, match="UTF-8"):
        parse_document("a.txt", "café".encode("latin-1"))


def test_nul_characters_are_removed():
    assert parse_document("a.txt", b"ab\x00cd") == [(None, "abcd")]


def test_empty_text_raises_no_text():
    with pytest.raises(NoTextError):
        parse_document("a.txt", b"  \n ")


def test_unsupported_extension():
    with pytest.raises(UnsupportedFileType, match=r"\.docx"):
        parse_document("report.docx", b"data")


def test_missing_extension():
    with pytest.raises(UnsupportedFileType):
        parse_document("README", b"data")


def test_pdf_pages_are_numbered_from_one():
    data = make_pdf(["First page text", "Second page text"])
    assert parse_document("a.pdf", data) == [
        (1, "First page text"),
        (2, "Second page text"),
    ]


def test_pdf_blank_pages_are_skipped_but_numbering_is_kept():
    data = make_pdf(["One", "", "Three"])
    assert parse_document("a.pdf", data) == [(1, "One"), (3, "Three")]


def test_pdf_with_no_text_raises_no_text():
    with pytest.raises(NoTextError):
        parse_document("scan.pdf", make_pdf(["", ""]))


def test_garbage_pdf_raises_parse_error():
    with pytest.raises(ParseError):
        parse_document("a.pdf", b"this is not a pdf")


def test_pdf_arabic_presentation_forms_are_normalised(monkeypatch):
    class FakePage:
        def extract_text(self):
            return "\ufe8d\ufedf"  # alef + lam as stored in PDFs (presentation forms)

    class FakeReader:
        is_encrypted = False

        def __init__(self, _stream):
            self.pages = [FakePage()]

    monkeypatch.setattr("app.parsing.PdfReader", FakeReader)
    assert parse_document("a.pdf", b"x") == [(1, "\u0627\u0644")]


def _stub_pdf_text(monkeypatch, text):
    class FakePage:
        def extract_text(self):
            return text

    class FakeReader:
        is_encrypted = False

        def __init__(self, _stream):
            self.pages = [FakePage()]

    monkeypatch.setattr("app.parsing.PdfReader", FakeReader)


def test_pdf_persian_letter_shapes_become_standard_arabic(monkeypatch):
    # Farsi yeh medial form + heh doachashmee, then Farsi kaf: what some PDF fonts produce.
    _stub_pdf_text(monkeypatch, "\u06be\ufbff\u06a9")
    assert parse_document("a.pdf", b"x") == [(1, "\u0647\u064a\u0643")]


def test_pdf_lam_alef_ligature_keeps_letter_order(monkeypatch):
    _stub_pdf_text(monkeypatch, "\ufef7")  # lam-alef-with-hamza ligature
    assert parse_document("a.pdf", b"x") == [(1, "\u0644\u0623")]


def test_real_arabic_pdf_has_standard_letters():
    from pathlib import Path

    pdf = Path(__file__).parent.parent / "evaluation" / "docs" / "ar_cloud_computing.pdf"
    if not pdf.exists():
        pytest.skip("evaluation document not present")
    text = " ".join(page for _, page in parse_document(pdf.name, pdf.read_bytes()))
    assert not set(text) & set("\u06cc\u06a9\u06be\u06c1")  # no Persian look-alikes
    assert "\u0627\u0644\u0623\u0646\u0638\u0645\u0629" in text  # "الأنظمة", not "األنظمة"