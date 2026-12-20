from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from ..base import Lottery
from ..textutil import html_to_text
from ._common import SOURCE, now_iso, zodiac_re


def _fmt(v: int) -> str:
    return f"{v:02d}" if 0 <= v <= 9 else str(v)   # 0-9 -> 01-09, 100 stays 100


def _pack(zodiac: str, ints: List[int]) -> Dict[str, Any]:
    nums = [_fmt(v) for v in ints]
    return {"zodiac": zodiac.upper(), "numbers": nums, "numbers_int": [int(x) for x in nums]}


def extract_main(text: str) -> Optional[Dict[str, Any]]:
    z = zodiac_re()
    for m in re.finditer(z + r"\s+(\d{1,3})\s+(\d{1,3})\s+(\d{1,3})\s+(\d{1,3})", text, re.I):
        ints = [int(x) for x in m.groups()[1:]]
        if all(0 <= v <= 100 for v in ints):
            return _pack(m.group(1), ints)
    for zm in re.finditer(z, text, re.I):
        found = [int(x) for x in re.findall(r"(?<!\d)(\d{1,3})(?!\d)",
                                            text[zm.end(): zm.end() + 180])]
        valid = [v for v in found if 0 <= v <= 100]
        if len(valid) >= 4:
            return _pack(zm.group(1), valid[:4])
    return None


class Handahana(Lottery):
    key = "handahana"
    slug = "handahana"
    name = "Handahana"
    firestore_doc = "handahana"
    firestore_sub = "results"
    max_misses = 3
    iso_style = "datetime"

    def doc_id(self, n: int) -> str:
        return f"handahana_{n:04d}"

    def parse(self, html: str, n: int, url: str) -> Optional[Dict[str, Any]]:
        text = html_to_text(html)
        if len(text) < 300:
            return None
        main = extract_main(text)
        if not main:
            return None
        ok, d = self.find_date(text, n)
        if not ok:
            return None
        date, date_iso = self.date_fields(d)
        return {
            "lottery": self.name,
            "lottery_slug": self.slug,
            "draw_number": n,
            "draw_number_str": f"{n:04d}",
            "date": date,
            "date_iso": date_iso,
            "main_result": main,
            "url": url,
            "scraped_at": now_iso(),
            "source": SOURCE,
        }
