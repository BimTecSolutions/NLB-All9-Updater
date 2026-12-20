from __future__ import annotations

import re
import time
from typing import Any, Dict, Optional

from firebase_admin import firestore

from ..base import Lottery
from ..textutil import draw_header_re, html_to_text


class MahajanaSampatha(Lottery):
    key = "mahajana-sampatha"
    slug = "mahajana-sampatha"
    name = "Mahajana Sampatha"
    firestore_doc = "mahajana-sampatha"
    firestore_sub = "mahajana-sampatha"
    order_field = "draw_number_int"
    first_draw = 6295
    max_misses = 2
    bases = ("https://www.nlb.lk",)

    def doc_id(self, n: int) -> str:
        return f"mahajana-sampatha-{n}"

    def parse(self, html: str, n: int, url: str) -> Optional[Dict[str, Any]]:
        text = html_to_text(html)
        head = draw_header_re(n).search(text)
        if not head:
            return None
        section = text[head.end(): head.end() + 500]
        # e.g. "W 3 7 4 5 3 7"
        for m in re.finditer(r"\b([A-Z])\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\b",
                             section, re.I):
            nums = [int(x) for x in m.groups()[1:]]
            if all(0 <= v <= 99 for v in nums):
                symbol, numbers = m.group(1), [f"{v:02d}" for v in nums]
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
            "draw_number_int": n,
            "date": date,
            "date_iso": date_iso,
            "symbol": symbol,
            "numbers": numbers,
            "found": True,
            "url": url,
            "timestamp": firestore.SERVER_TIMESTAMP,
            "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
