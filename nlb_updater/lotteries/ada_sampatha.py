from __future__ import annotations

import re
from typing import Any, Dict, Optional

from ..base import Lottery
from ..textutil import html_to_text
from ._common import SOURCE, now_iso


def extract_main(text: str) -> Optional[Dict[str, Any]]:
    """Row 1: 2 digits | Row 2: 3 digits | Row 3: 4 digits + letter."""
    d = r"[0-9]"
    combined = re.search(
        rf"(?<!\d)({d})\s+({d}).{{0,100}}?({d})\s+({d})\s+({d})"
        rf".{{0,100}}?({d})\s+({d})\s+({d})\s+({d})\s+([A-Za-z])",
        text, re.I)
    if combined:
        v = combined.groups()
        row1, row2, row3, letter = list(v[0:2]), list(v[2:5]), list(v[5:9]), v[9].upper()
    else:  # token fallback: the 9 single digits right before any letter
        toks = [a or b for a, b in re.findall(r"(?<!\d)([0-9])(?!\d)|([A-Za-z])", text)]
        for i, t in enumerate(toks):
            if i >= 9 and re.fullmatch(r"[A-Za-z]", t) and all(
                    re.fullmatch(r"[0-9]", x) for x in toks[i - 9:i]):
                prev = toks[i - 9:i]
                row1, row2, row3, letter = prev[0:2], prev[2:5], prev[5:9], t.upper()
                break
        else:
            return None
    return {
        "row_1": row1, "row_2": row2, "row_3": row3, "letter": letter,
        "row_1_int": [int(x) for x in row1],
        "row_2_int": [int(x) for x in row2],
        "row_3_int": [int(x) for x in row3],
    }


class AdaSampatha(Lottery):
    key = "ada-sampatha"
    slug = "ada-sampatha"
    name = "Ada Sampatha"
    firestore_doc = "ada-sampatha"
    firestore_sub = "results"
    max_misses = 3
    iso_style = "datetime"

    def doc_id(self, n: int) -> str:
        return f"ada-sampatha_{n:04d}"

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
