"""GSTIN format check. Used for the company and for parties.

A GSTIN has 15 characters: state code (2 digits), PAN (10), entity number (1),
the letter Z (1), and a check character (1). The check character uses the
published mod-36 algorithm.
"""

import re

_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_check_char(first_14: str) -> str:
    total = 0
    for i, ch in enumerate(first_14):
        product = _CHARS.index(ch) * (2 if i % 2 else 1)
        total += product // 36 + product % 36
    return _CHARS[(36 - total % 36) % 36]


def gstin_problem(gstin: str) -> str | None:
    """Return None for a valid GSTIN, or a short reason why it is not valid."""
    if not _PATTERN.match(gstin):
        return "A GSTIN has 15 characters: 2 digits, the PAN, 1 entity character, Z, and 1 check character"
    if not 1 <= int(gstin[:2]) <= 38 and gstin[:2] != "97":
        return "The first 2 digits are not a valid state code"
    if gstin_check_char(gstin[:14]) != gstin[14]:
        return "The check character is not correct. Look for a typing mistake"
    return None
