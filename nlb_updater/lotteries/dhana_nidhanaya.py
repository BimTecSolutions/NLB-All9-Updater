from __future__ import annotations

import re
from typing import Any, Dict, Optional

from ..base import Lottery
from ..dates import find_date
from ..textutil import normalize, soup_of
from ._common import SOURCE, now_iso


def _bonus_from_text(text: str) -> Optional[Dict[str, Any]]:
    m = re.search(r"Sunday\s+Bonus", text, re.I)
    if not m:
        return None
    seg = text[m.end(): m.end() + 250]
    four = re.search(r"(?<!\d)(\d{4})(?!\d)", seg)
    if four:
        digits = list(four.group(1))
    else:
        digits = re.findall(r"(?<!\d)([0-9])(?!\d)", seg)[:4]
        if len(digits) < 4:
            return None
    return {"numbers": digits, "numbers_int": [int(x) for x in digits], "raw_text": seg[:200]}


class DhanaNidhanaya(Lottery):
    key = "dhana-nidhanaya"
    slug = "dhana-nidhanaya"
    name = "Dhana Nidhanaya"
    firestore_doc = "dhana_nidanaya"    # spelling as in the existing database
    firestore_sub = "results"
    max_misses = 1

    def doc_id(self, n: int) -> str:
        return f"{self.slug}_{n}"

    def _from_block(self, soup, n: int):
        for block in soup.select("div.lresult") or soup.select(".lresult"):
            btxt = normalize(block.get_text(" ", strip=True))
            if not re.search(rf"Draw\s*No\.?\s*:?\s*0*{n}(?!\d)", btxt, re.I):
                continue
            lists = block.select("ol")
            if not lists:
                continue
            letter, numbers = "", []
            for li in lists[0].find_all("li"):
                classes = li.get("class", []) or []
                val = li.get_text(strip=True)
                if "More" in classes or not val:
                    continue
                if "Letter" in classes or re.fullmatch(r"[A-Za-z]", val):
                    letter = val.upper()
                elif re.fullmatch(r"\d{1,2}", val):
                    numbers.append(f"{int(val):02d}")
            if len(numbers) < 4:
                continue
            bonus = None
            for extra in lists[1:]:
                digits = [li.get_text(strip=True) for li in extra.find_all("li")
                          if re.fullmatch(r"\d", li.get_text(strip=True) or "")]
                if len(digits) >= 4:
                    bonus = {"numbers": digits[:4], "numbers_int": [int(x) for x in digits[:4]],
                             "raw_text": normalize(extra.get_text(" ", strip=True))[:200]}
                    break
            return letter or None, numbers[:4], btxt, bonus or _bonus_from_text(btxt)
        return None

    def _from_text(self, text: str, n: int):
        m = re.search(rf"Draw\s*No\.?\s*:?\s*0*{n}(?!\d)", text, re.I)
        if not m:
            return None
        sec = normalize(text[m.start(): m.start() + 600])
        f = re.search(r"\b([A-Z])\s+(\d{1,2})\s+(\d{1,2})\s+(\d{1,2})\s+(\d{1,2})\b", sec)
        if not f:
            return None
        return (f.group(1).upper(), [f"{int(f.group(i)):02d}" for i in range(2, 6)],
                sec, _bonus_from_text(sec))

    def parse(self, html: str, n: int, url: str) -> Optional[Dict[str, Any]]:
        soup = soup_of(html)
        found = self._from_block(soup, n)
        if not found:
            found = self._from_text(normalize(soup.get_text(" ", strip=True)), n)
        if not found:
            return None
        symbol, numbers, context, bonus = found
        d = find_date(context)
        if d is None:   # last resort: a window around the draw header on the whole page
            page = normalize(soup.get_text(" ", strip=True))
            near = re.search(rf"Draw\s*No\.?\s*:?\s*0*{n}(?!\d)", page, re.I)
            if near:
                d = find_date(page[max(0, near.start() - 200): near.start() + 400])
        ok, d = self.find_date(context, n) if d is None else (True, d)
        if not ok:
            return None
        date, date_iso = self.date_fields(d)
        out = {
            "lottery": self.name,
            "lottery_slug": self.slug,
            "draw_number": n,
            "draw_number_str": str(n),
            "date": date,
            "date_iso": date_iso,
            "symbol": symbol,
            "numbers": numbers,
            "numbers_int": [int(x) for x in numbers],
            "url": url,
            "scraped_at": now_iso(),
            "source": SOURCE,
        }
        if bonus:
            out["sunday_bonus"] = bonus
        return out
