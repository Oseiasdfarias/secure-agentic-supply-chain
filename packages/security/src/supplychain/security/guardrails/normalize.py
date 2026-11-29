"""Text normalization for matching: invisible characters, look-alike letters, dashes, accents, case and
spacing must not hide a word or a code.

Two views, both with an index map back to the original characters (so masking hits the right ones):
- ``canonical_with_map``: invisible characters dropped, compatibility forms (fullwidth digits) and dash
  variants unified, look-alikes mapped to Latin; **case and accents kept** (for user regexes like
  ``DISC-[A-Z]{3}-\\d{4}``).
- ``fold_with_map``: the canonical view, then accents removed, case folded and whitespace collapsed
  (for denied words and injection cues).
"""

from __future__ import annotations

import unicodedata
from functools import lru_cache

ZERO_WIDTH = frozenset(map(chr, (0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0x00AD)))
DASHES = frozenset(map(chr, (0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2015, 0x2212, 0xFE58, 0xFE63, 0xFF0D)))
# Cyrillic and Greek letters that look Latin (a minimal confusables table, not all of Unicode's),
# written as code points so the source itself has no look-alikes
_LOOKALIKES = {
    0x0430: "a", 0x0435: "e", 0x043E: "o", 0x0440: "p", 0x0441: "c", 0x0443: "y", 0x0445: "x",
    0x0456: "i", 0x0458: "j", 0x0455: "s", 0x0501: "d", 0x0410: "A", 0x0412: "B", 0x0415: "E",
    0x041A: "K", 0x041C: "M", 0x041D: "H", 0x041E: "O", 0x0420: "P", 0x0421: "C", 0x0422: "T",
    0x0425: "X", 0x0406: "I", 0x0408: "J", 0x0405: "S", 0x03BF: "o", 0x03B1: "a", 0x03B5: "e",
    0x03B9: "i", 0x03C7: "x", 0x03BA: "k", 0x03BD: "v", 0x03C1: "p", 0x03C4: "t", 0x03C5: "u",
    0x039F: "O", 0x0391: "A", 0x0392: "B", 0x0395: "E", 0x0397: "H", 0x0399: "I", 0x039A: "K",
    0x039C: "M", 0x039D: "N", 0x03A1: "P", 0x03A4: "T", 0x03A7: "X", 0x03A5: "Y", 0x0396: "Z",
}  # fmt: skip
CONFUSABLES = str.maketrans(_LOOKALIKES)
COMBINING_GRAPHEME_JOINER = chr(0x034F)
VARIATION_SELECTORS = (chr(0xFE00), chr(0xFE0F))
VARIATION_SELECTORS_SUPPLEMENT = (chr(0xE0100), chr(0xE01EF))


def is_invisible(ch: str) -> bool:
    """Format characters (zero-width, invisible operators, soft hyphen), the combining grapheme joiner
    and variation selectors: they render as nothing and only serve to split a word."""
    return (
        ch in ZERO_WIDTH
        or unicodedata.category(ch) == "Cf"
        or ch == "͏"
        or VARIATION_SELECTORS[0] <= ch <= VARIATION_SELECTORS[1]
        or VARIATION_SELECTORS_SUPPLEMENT[0] <= ch <= VARIATION_SELECTORS_SUPPLEMENT[1]
    )


def canonical_with_map(text: str) -> tuple[str, list[int]]:
    out: list[str] = []
    index: list[int] = []
    for i, ch in enumerate(text):
        if is_invisible(ch):
            continue
        unified = "-" if ch in DASHES else ch
        for c in unicodedata.normalize("NFKC", unified).translate(CONFUSABLES):
            out.append(c)
            index.append(i)
    return "".join(out), index


def fold_with_map(text: str) -> tuple[str, list[int]]:
    """Folded text plus, for each folded character, the index of the original character it came from."""
    canonical, canonical_index = canonical_with_map(text)
    out: list[str] = []
    index: list[int] = []
    for ch, i in zip(canonical, canonical_index, strict=True):
        if ch.isspace():
            if out and out[-1] != " ":
                out.append(" ")
                index.append(i)
            continue
        for part in unicodedata.normalize("NFKD", ch):
            if unicodedata.combining(part):
                continue
            for c in part.casefold():
                out.append(c)
                index.append(i)
    while out and out[-1] == " ":
        out.pop()
        index.pop()
    return "".join(out), index


@lru_cache(maxsize=64)  # every guardrail step folds the same text: fold it once per pipeline run
def fold(text: str) -> str:
    return fold_with_map(text)[0]
