from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from ..base import Lottery
from ..textutil import html_to_text, mentions_draw
from ._common import SOURCE, now_iso, zodiac_re


def _pack(zodiac: str, raw: List[str]) -> Dict[str, Any]:
    numbers = [f"{int(x):02d}" for x in raw]
    return {"zodiac": zodiac.upper(), "numbers": numbers, "numbers_int": [int(x) for x in numbers]}


def extract_main(text: str) -> Optional[Dict[str, Any]]:
    z = zodiac_re()
    m = re.search(z + r"\s+(\d{1,2})\s+(\d{1,2})\s+(\d{1,2})(?!\d)", text, re.I)
    if m:
        return _pack(m.group(1), [m.group(2), m.group(3), m.group(4)])
    for zm in re.finditer(z, text, re.I):
        nums = re.findall(r"(?<!\d)(\d{1,2})(?!\d)", text[zm.end(): zm.end() + 80])
        if len(nums) >= 3:
            return _pack(zm.group(1), nums[:3])
    for promo in re.finditer(r"Promotional\s+Draw", text, re.I):
        before = text[max(0, promo.start() - 300): promo.start()]
        zs = list(re.finditer(z, before, re.I))
        if zs:
            nums = re.findall(r"(?<!\d)(\d{1,2})(?!\d)", before[zs[-1].end():])
            if len(nums) >= 3:
                return _pack(zs[-1].group(1), nums[-3:])
    return None


def extract_promo(text: str) -> Optional[Dict[str, Any]]:
    for promo in re.finditer(r"Promotional\s+Draw", text, re.I):
        digits = re.findall(r"(?<!\d)([0-9])(?!\d)", text[promo.end(): promo.end() + 150])
        if len(digits) >= 4:
            return {"numbers": digits[:4], "numbers_int": [int(x) for x in digits[:4]]}
    return None


class SubaDawasak(Lottery):
    key = "suba-dawasak"
    slug = "suba-dawasak"
    name = "Suba Dawasak"
    firestore_doc = "suba-dawasak"
    firestore_sub = "results"
    max_misses = 2
    iso_style = "datetime"

    def doc_id(self, n: int) -> str:
        return f"suba-dawasak_{n:04d}"

    def parse(self, html: str, n: int, url: str) -> Optional[Dict[str, Any]]:
        text = html_to_text(html)
        if len(text) < 300 or not mentions_draw(text, n):
            return None
        main = extract_main(text)
        if not main:
            return None
        ok, d = self.find_date(text, n)
        if not ok or d is None:      # Suba never stored a guessed date
            return None
        date, date_iso = self.date_fields(d)
        promo = extract_promo(text)
        out = {
            "lottery": self.name,
            "lottery_slug": self.slug,
            "draw_number": n,
            "draw_number_str": f"{n:04d}",
            "date": date,
            "date_iso": date_iso,
            "main_result": main,
            "has_promotional_draw": promo is not None,
            "url": url,
            "scraped_at": now_iso(),
            "source": SOURCE,
        }
        if promo:
            out["promotional_draw"] = promo
        return out
