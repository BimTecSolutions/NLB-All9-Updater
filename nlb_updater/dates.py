"""Date extraction / formatting shared by every lottery."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

_MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|"
    r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)
_WEEKDAY = r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day"
_TEXT = rf"(?<![A-Za-z])(?:{_WEEKDAY},?\s+)?({_MONTH}\.?\s+\d{{1,2}},?\s+\d{{4}})"
_NUM = r"(?<!\d)(\d{4}[-/.]\d{1,2}[-/.]\d{1,2})(?!\d)"

_LABELLED = [
    re.compile(r"(?<![A-Za-z])(?:Draw\s+)?Date\s*[:\-]?\s*" + _TEXT.replace("(?<![A-Za-z])", ""), re.I),
    re.compile(r"(?<![A-Za-z])(?:Draw\s+)?Date\s*[:\-]?\s*" + _NUM, re.I),
]
_LOOSE = [re.compile(_TEXT, re.I), re.compile(_NUM)]

_FORMATS = ("%B %d, %Y", "%B %d %Y", "%b %d, %Y", "%b %d %Y")


def parse_date(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    s = re.sub(r"\s+", " ", raw.strip())
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    s = re.sub(rf"^{_WEEKDAY},?\s+", "", s, flags=re.I)
    s = re.sub(r"\bSept\b", "Sep", s, flags=re.I).replace(".", "")
    for fmt in _FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


@dataclass(frozen=True)
class DrawDate:
    dt: datetime

    @property
    def display(self) -> str:
        """'September 5, 2026' (no weekday, no zero padding)."""
        return f"{self.dt.strftime('%B')} {self.dt.day}, {self.dt.year}"

    @property
    def iso_date(self) -> str:
        return self.dt.strftime("%Y-%m-%d")

    @property
    def iso_datetime(self) -> str:
        return self.dt.strftime("%Y-%m-%dT00:00:00")


def find_date(text: str) -> Optional[DrawDate]:
    """Prefer a 'Date:' labelled value, else the first plausible date."""
    for rx in _LABELLED + _LOOSE:
        for m in rx.finditer(text):
            dt = parse_date(m.group(1))
            if dt:
                return DrawDate(dt)
    return None
