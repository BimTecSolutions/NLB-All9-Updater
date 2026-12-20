from __future__ import annotations

import re
from typing import Any, Dict, Optional

from ..base import Lottery
from ..textutil import draw_header_re, html_to_text
from ._common import SOURCE, now_iso


class NLBJaya(Lottery):
    key = "nlb-jaya"
    slug = "nlb-jaya"
    name = "NLB Jaya"
    firestore_doc = "NLB_Jaya"          # capitalised in the existing database
    firestore_sub = "NLB_Jaya"
    max_misses = 1
    iso_style = "datetime"
    bases = ("https://www.nlb.lk",)

    def doc_id(self, n: int) -> str:
        return f"NLB-Jaya-{n:04d}"

    def parse(self, html: str, n: int, url: str) -> Optional[Dict[str, Any]]:
        text = html_to_text(html)
        head = draw_header_re(n).search(text)
        if not head:
            return None
        section = text[head.end(): head.end() + 1000]

        main = None
        for m in re.finditer(r"\b([A-Z])\s*([0-9])\s*([0-9])\s*([0-9])\s*([0-9])\b", section, re.I):
            main = (m.group(1).upper(), [int(x) for x in m.groups()[1:5]])
            break
        if main is None:
            return None
        symbol, nums = main

        bonus = (re.search(r"Sunday\s*Bonus\s*[:\-]?\s*([0-9])\s*[,\-]?\s*([0-9])\s*[,\-]?\s*"
                           r"([0-9])\s*[,\-]?\s*([0-9])\b", section, re.I)
                 or re.search(r"Sunday\s*Bonus(?:\s+Number)?\D{0,20}([0-9])\D{0,5}([0-9])"
                              r"\D{0,5}([0-9])\D{0,5}([0-9])\b", section, re.I | re.S))
        bonus_ints = [int(x) for x in bonus.groups()[-4:]] if bonus else []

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
            "symbol": symbol,
            "numbers": [f"{v:02d}" for v in nums],      # existing format ("05"), kept as-is
            "numbers_int": nums,
            "sunday_bonus_numbers": [f"{v:02d}" for v in bonus_ints],
            "sunday_bonus_numbers_int": bonus_ints,
            "has_sunday_bonus": bool(bonus_ints),
            "url": url,
            "scraped_at": now_iso(),
            "source": SOURCE,
        }
