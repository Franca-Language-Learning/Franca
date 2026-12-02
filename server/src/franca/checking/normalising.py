"""The normalised form of a typed answer, which is compared with the normalised accepted answers (story E07-001).

These differences between an answer and an accepted answer are left out of the comparison:

- the Unicode form: the text is put in form NFC, so an é typed as e and a combining accent is the same as é;
- capitals, unless the answer is case-sensitive;
- spaces and punctuation at the ends, such as a full stop or quotation marks around the answer, and runs of spaces
  inside it. An apostrophe and a hyphen at the ends are kept, because the Dutch short forms 't and 's start with one,
  and a word part such as -heid starts with the other;
- typographic apostrophes and quotation marks, which are read as ' and ";
- the Dutch letter ij typed as one character (U+0132 and U+0133), which is read as the two letters i and j.

Punctuation inside the answer is kept, so a comma left out is a difference of one character.

The pack has no list of short forms, so 't is not read as het, and an accepted answer is needed for each spelling that
is right.
"""

from __future__ import annotations

import unicodedata

# Characters typed for an apostrophe: the typographic apostrophe and the opening single quotation mark, the modifier
# letter apostrophe, the acute and grave accents on their own, and the prime.
APOSTROPHES = str.maketrans(
    dict.fromkeys(
        [
            "\N{RIGHT SINGLE QUOTATION MARK}",
            "\N{LEFT SINGLE QUOTATION MARK}",
            "\N{SINGLE HIGH-REVERSED-9 QUOTATION MARK}",
            "\N{MODIFIER LETTER APOSTROPHE}",
            "\N{ACUTE ACCENT}",
            "\N{GRAVE ACCENT}",
            "\N{PRIME}",
        ],
        "'",
    )
)
QUOTATION_MARKS = str.maketrans(
    dict.fromkeys(
        [
            "\N{LEFT DOUBLE QUOTATION MARK}",
            "\N{RIGHT DOUBLE QUOTATION MARK}",
            "\N{DOUBLE LOW-9 QUOTATION MARK}",
            "\N{DOUBLE HIGH-REVERSED-9 QUOTATION MARK}",
            "\N{LEFT-POINTING DOUBLE ANGLE QUOTATION MARK}",
            "\N{RIGHT-POINTING DOUBLE ANGLE QUOTATION MARK}",
            "\N{SINGLE LEFT-POINTING ANGLE QUOTATION MARK}",
            "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK}",
        ],
        '"',
    )
)
IJ_LETTERS = str.maketrans({"\N{LATIN CAPITAL LIGATURE IJ}": "IJ", "\N{LATIN SMALL LIGATURE IJ}": "ij"})

# Punctuation that is kept at the ends of an answer (see the module docstring).
KEPT_AT_THE_ENDS = frozenset("'-")


def normalise(text: str, *, case_sensitive: bool = False) -> str:
    """The text in the normalised form described in the module docstring. Normalising it again gives the same text."""
    text = unicodedata.normalize("NFC", text)
    if not case_sensitive:
        text = text.casefold()
    text = text.translate(APOSTROPHES).translate(QUOTATION_MARKS).translate(IJ_LETTERS)
    # casefold can give a letter and a combining mark that NFC puts together again.
    text = unicodedata.normalize("NFC", text)
    start, end = 0, len(text)
    while start < end and is_trimmed(text[start]):
        start += 1
    while end > start and is_trimmed(text[end - 1]):
        end -= 1
    return " ".join(text[start:end].split())


def is_trimmed(character: str) -> bool:
    """Whether a character at an end of an answer is left out: a space, or punctuation other than ' and -."""
    if character.isspace():
        return True
    return unicodedata.category(character).startswith("P") and character not in KEPT_AT_THE_ENDS


def without_accents(text: str) -> str:
    """The text with its combining marks left out, in form NFC, so that é and ë are read as e."""
    decomposed = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", "".join(character for character in decomposed if not unicodedata.combining(character)))
