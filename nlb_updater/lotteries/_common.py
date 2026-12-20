from __future__ import annotations

import re
from datetime import datetime

SOURCE = "National Lotteries Board, Sri Lanka"

ZODIAC_SIGNS = [
    "ARIES", "TAURUS", "GEMINI", "CANCER", "LEO", "VIRGO",
    "LIBRA", "SCORPIO", "SAGITTARIUS", "CAPRICORN", "AQUARIUS", "PISCES",
]


def zodiac_re() -> str:
    signs = sorted(ZODIAC_SIGNS, key=len, reverse=True)
    return r"\b(" + "|".join(signs) + r")\b"


def now_iso() -> str:
    return datetime.now().isoformat()


def digits_after(text: str, pattern: str, count: int, window: int):
    """First `count` standalone single digits within `window` chars after `pattern`."""
    m = re.search(pattern, text, re.I)
    if not m:
        return None
    seg = text[m.end(): m.end() + window]
    found = re.findall(r"(?<!\d)([0-9])(?!\d)", seg)
    return found[:count] if len(found) >= count else None
