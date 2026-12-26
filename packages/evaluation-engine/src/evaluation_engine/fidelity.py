"""Compare what a voice was asked to say with what Saaras heard."""

import re
import unicodedata
from collections.abc import Hashable, Sequence
from dataclasses import dataclass

DEVANAGARI = "\u0900-\u097f"


@dataclass(frozen=True)
class Detail:
    """An amount, ID, date or time that must survive. `accept` lists other correct ways to write it."""

    value: str
    accept: tuple[str, ...] = ()


@dataclass(frozen=True)
class Fidelity:
    kept: list[str]
    changed: list[str]
    word_edits: int
    words: int
    character_edits: int
    characters: int


def compare(text: str, transcript: str, details: Sequence[Detail] = ()) -> Fidelity:
    """Count edits after treating every accepted form of a detail as the same word."""
    expected, heard = _normalise(text), _normalise(transcript)
    kept, changed = [], []
    for number, detail in enumerate(details):
        forms = sorted({_normalise(form) for form in (detail.value, *detail.accept)}, key=len, reverse=True)
        pattern = re.compile(rf"(?<![\w{DEVANAGARI}])(?:{'|'.join(map(re.escape, forms))})(?![\w{DEVANAGARI}])")
        expected = pattern.sub(f"detail{number}", expected)
        heard, found = pattern.subn(f"detail{number}", heard)
        (kept if found else changed).append(detail.value)
    reference, result = expected.split(), heard.split()
    letters, heard_letters = "".join(reference), "".join(result)
    return Fidelity(kept, changed, edits(reference, result), len(reference),
                    edits(letters, heard_letters), len(letters))


def edits(expected: Sequence[Hashable], heard: Sequence[Hashable]) -> int:
    """The fewest substitutions, insertions and deletions that turn one sequence into the other."""
    row = list(range(len(heard) + 1))
    for i, left in enumerate(expected, 1):
        previous, row[0] = row[0], i
        for j, right in enumerate(heard, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (left != right))
    return row[-1]


def _normalise(text: str) -> str:
    """Drop punctuation, case and optional Hindi spelling marks, which do not change what was said."""
    text = unicodedata.normalize("NFKD", text).casefold().replace("\u093c", "").replace("\u0901", "\u0902")
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    text = re.sub(rf"[^\w{DEVANAGARI}₹%:]|[।॥]", " ", text)
    return " ".join(re.sub(r":(?!\d)", " ", text).split())
