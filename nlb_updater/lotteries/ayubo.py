from __future__ import annotations

import re
from typing import Any, Dict, Optional

from ..base import Lottery
from ..textutil import html_to_text
from ._common import SOURCE, now_iso


class Ayubo(Lottery):
    key = "ayubo"
    slug = "ayubo"
    name = "Ayubo"
    firestore_doc = "ayubo"
    firestore_sub = "results"
    max_misses = 1
    iso_style = "datetime"

    def doc_id(self, n: int) -> str:
        return f"ayubo_{n:04d}"

    def parse(self, html: str, n: int, url: str) -> Optional[Dict[str, Any]]:
        text = html_to_text(html)
        if len(text) < 300:
            return None

        # A page that shows a different draw means draw n is not published yet.
        m = re.search(r"Draw\s*No\.?\s*:?\s*0*(\d+)", text, re.I)
        if m and int(m.group(1)) != n:
            return None

        # Only look between the first 'Draw No' and 'Prize Structure' so the
        # site menu / prize tables are never mistaken for the result.
        start = re.search(r"Draw\s*No", text, re.I)
        if not start:
            return None
        block = text[start.start(): start.start() + 400]
        end = re.search(r"Prize\s*Structure", block, re.I)
        if end:
            block = block[: end.start()]
        r = re.search(r"(?<![A-Za-z])([A-Z])\s*(\d)\s*(\d)\s*(\d)\s*(\d)(?!\d)", block)
        if not r:
            return None
        digits = [r.group(i) for i in range(2, 6)]

        ok, d = self.find_date(text, n)
        if not ok or d is None:
            return None
        date, date_iso = self.date_fields(d)
        return {
            "lottery": self.name,
            "lottery_slug": self.slug,
            "draw_number": n,
            "draw_number_str": f"{n:04d}",
            "date": date,
            "date_iso": date_iso,
            "main_result": {
                "letter": r.group(1),
                "numbers": digits,
                "numbers_int": [int(x) for x in digits],
            },
            "url": url,
            "scraped_at": now_iso(),
            "source": SOURCE,
        }
