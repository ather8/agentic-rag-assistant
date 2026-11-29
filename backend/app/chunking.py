import re

# A sentence ends at . ! ? … or the Arabic question mark ؟ followed by whitespace,
# or at a blank line (paragraph break).
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?…؟])\s+|\n\s*\n")


def split_sentences(text: str) -> list[str]:
    """Split text into sentences, collapsing runs of whitespace inside each one."""
    parts = _SENTENCE_BOUNDARY.split(text.replace("\r\n", "\n"))
    sentences = (" ".join(part.split()) for part in parts)
    return [s for s in sentences if s]


def _hard_split(sentence: str, max_chars: int) -> list[str]:
    """Break a sentence longer than max_chars on word boundaries."""
    if len(sentence) <= max_chars:
        return [sentence]

    pieces: list[str] = []
    current = ""
    for word in sentence.split(" "):
        while len(word) > max_chars:  # a single huge "word", e.g. a long URL
            if current:
                pieces.append(current)
                current = ""
            pieces.append(word[:max_chars])
            word = word[max_chars:]
        candidate = f"{current} {word}" if current else word
        if len(candidate) > max_chars:
            pieces.append(current)
            current = word
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def _joined_len(parts: list[str]) -> int:
    return sum(len(p) for p in parts) + max(len(parts) - 1, 0)


def _overlap_tail(sentences: list[str], overlap_chars: int) -> list[str]:
    """The last sentences of a chunk that fit in overlap_chars (may be none)."""
    tail: list[str] = []
    size = 0
    for sentence in reversed(sentences):
        size += len(sentence) + (1 if tail else 0)
        if size > overlap_chars:
            break
        tail.insert(0, sentence)
    return tail


def chunk_text(text: str, max_chars: int = 800, overlap_chars: int = 120) -> list[str]:
    """Group sentences into chunks of at most max_chars characters.

    Consecutive chunks share up to overlap_chars of trailing sentences, so an
    answer that straddles a chunk boundary is still found whole in one of them.
    """
    if max_chars < 1:
        raise ValueError("max_chars must be at least 1")
    if not 0 <= overlap_chars < max_chars:
        raise ValueError("overlap_chars must be >= 0 and smaller than max_chars")

    sentences = [
        piece for sentence in split_sentences(text) for piece in _hard_split(sentence, max_chars)
    ]

    chunks: list[str] = []
    current: list[str] = []
    for sentence in sentences:
        if current and _joined_len(current + [sentence]) > max_chars:
            chunks.append(" ".join(current))
            current = _overlap_tail(current, overlap_chars)
            if current and _joined_len(current + [sentence]) > max_chars:
                current = []  # the overlap leaves no room for the new sentence
        current.append(sentence)
    if current:
        chunks.append(" ".join(current))
    return chunks