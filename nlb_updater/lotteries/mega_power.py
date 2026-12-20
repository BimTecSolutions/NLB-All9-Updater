from __future__ import annotations

import re
from typing import Any, Dict, Optional

from ..base import Lottery
from ..textutil import draw_header_re, html_to_text


class MegaPower(Lottery):
    key = "mega-power"
    slug = "mega-power"
    name = "Mega Power"
    firestore_doc = "mega-power"
    firestore_sub = "mega-power"
    # Old documents have no integer field; new ones get draw_number_int.
    # Run scripts/backfill_draw_number_int.py once for the old ones.
    order_field = "draw_number_int"
    max_misses = 1
    bases = ("https://www.nlb.lk",)

    def doc_id(self, n: int) -> str:
        return f"mega-power-{n}"

    def parse(self, html: str, n: int, url: str) -> Optional[Dict[str, Any]]:
        text = html_to_text(html)
        head = draw_header_re(n).search(text)
        if not head:
            return None
        section = text[head.end(): head.end() + 300]
        # e.g. "V 24 03 18 29 71"  (letter + exactly 5 numbers)
        for m in re.finditer(r"\b([A-Z])\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\b",
                             section, re.I):
            nums = [int(x) for x in m.groups()[1:]]
            if all(0 <= v <= 99 for v in nums):
                symbol, numbers = m.group(1).upper(), [f"{v:02d}" for v in nums]
                break
        else:
            return None
        ok, d = self.find_date(text, n)
        if not ok:
            return None
        date, date_iso = self.date_fields(d)
        return {
            "lottery": self.name,
            "draw_number": str(n),
            "draw_number_int": n,          # new vs. the old scraper: enables the 1-read lookup
            "date": date,
            "date_iso": date_iso,
            "symbol": symbol,
            "numbers": numbers,
            "url": url,
        }
