import unicodedata
from io import BytesIO
from pathlib import PurePath

from pypdf import PdfReader
from pypdf.errors import PyPdfError

SUPPORTED_EXTENSIONS = (".txt", ".md", ".pdf")


class ParseError(ValueError):
    """The file could not be turned into text (the message is safe to show a user)."""


class UnsupportedFileType(ParseError):
    pass


class NoTextError(ParseError):
    pass


def _clean(text: str) -> str:
    # PostgreSQL text columns cannot store NUL characters, and PDFs sometimes contain them.
    return text.replace("\x00", "").strip()


# Some PDF fonts (for example Chrome's "Save as PDF" of Wikipedia pages) store Arabic letters
# with the glyph shapes of Persian/Urdu letters. After NFKC they become Persian code points, so
# an ordinary Arabic query would not match the stored text. Map them back to standard Arabic.
# (This would also alter genuinely Persian or Urdu PDFs; this app targets Arabic and English.)
_PERSIAN_TO_ARABIC = str.maketrans(
    {
        "\u06cc": "\u064a",  # Farsi yeh -> yeh
        "\u06a9": "\u0643",  # Farsi kaf -> kaf
        "\u06be": "\u0647",  # heh doachashmee -> heh
        "\u06c1": "\u0647",  # heh goal -> heh
    }
)


def _normalise_pdf_text(text: str) -> str:
    # PDFs store Arabic as "presentation forms" (distinct code points per letter shape);
    # NFKC maps them back to normal letters so search and the model see ordinary Arabic.
    return _clean(unicodedata.normalize("NFKC", text).translate(_PERSIAN_TO_ARABIC))


def parse_document(filename: str, data: bytes) -> list[tuple[int | None, str]]:
    """Turn an uploaded file into (page, text) pairs.

    page is the 1-based page number for PDFs and None for plain text, so that
    citations can point at the right page later. Pages without text are skipped.
    """
    suffix = PurePath(filename).suffix.lower()
    if suffix in (".txt", ".md"):
        pages = _parse_text(data)
    elif suffix == ".pdf":
        pages = _parse_pdf(data)
    else:
        raise UnsupportedFileType(
            f"Unsupported file type '{suffix or filename}'. "
            f"Supported: {', '.join(SUPPORTED_EXTENSIONS)}"
        )
    if not pages:
        raise NoTextError(
            "No text could be extracted. If this is a scanned PDF it needs OCR, "
            "which is not supported."
        )
    return pages


def _parse_text(data: bytes) -> list[tuple[int | None, str]]:
    try:
        # utf-8-sig also strips the BOM that Windows editors like to add
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ParseError("Text files must be UTF-8 encoded.") from exc
    text = _clean(text)
    return [(None, text)] if text else []


def _parse_pdf(data: bytes) -> list[tuple[int | None, str]]:
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ParseError("Password-protected PDFs are not supported.")
        pages = []
        for number, page in enumerate(reader.pages, start=1):
            text = _normalise_pdf_text(page.extract_text() or "")
            if text:
                pages.append((number, text))
        return pages
    except ParseError:
        raise
    except PyPdfError as exc:
        raise ParseError(f"Could not read this PDF: {exc}") from exc