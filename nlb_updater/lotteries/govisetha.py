"""Govisetha.

nlb.lk lists the newest Govisetha results on one page, so a single request per
run tells us what exists; individual draw pages are only requested for older gaps.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from firebase_admin import firestore

from ..base import Lottery
from ..dates import find_date
from ..http import FetchError, NlbClient
from ..textutil import log_warning, soup_of

BASE = "https://www.nlb.lk"


class Govisetha(Lottery):
    key = "govisetha"
    slug = "govisetha"
    name = "Govisetha"
    firestore_doc = "govisetha"
    firestore_sub = "govisetha"
    order_field = "draw_number_int"
    first_draw = 4534
    max_misses = 1
    bases = (BASE,)

    def __init__(self) -> None:
        super().__init__()
        self._rows: Dict[int, Dict[str, Any]] = {}

    def doc_id(self, n: int) -> str:
        return f"govisetha-{n}"

    # ------------------------------------------------------------- row parsing
    def _payload(self, n: int, date_text: str, symbol: str, numbers: List[str], url: str):
        d = find_date(date_text)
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
            "updated_at": datetime.now().isoformat(),
        }

    def _parse_row(self, row, expected: Optional[int] = None) -> Optional[Dict[str, Any]]:
        cells = row.find_all("td")
        if len(cells) < 2:
            return None
        bold = cells[0].find("b")
        if not bold or not bold.get_text(strip=True).isdigit():
            return None
        n = int(bold.get_text(strip=True))
        if expected is not None and n != expected:
            return None
        letter = row.select_one('li[title="Letter"]')
        nums = row.select('li[title="Number-1"], li[title="Number-2"], '
                          'li[title="Number-3"], li[title="Number-4"]')
        if not letter or len(nums) < 4 or not letter.get_text(strip=True):
            return None
        values = [e.get_text(strip=True) for e in nums[:4]]
        if not all(re.fullmatch(r"\d{1,2}", v) for v in values):
            return None
        url = f"{BASE}/results/{self.slug}/{n}"
        link = row.find("a", href=True)
        if link and "govisetha" in link["href"].lower():
            href = link["href"]
            url = href if href.startswith("http") else f"{BASE}/{href.lstrip('/')}"
        payload = self._payload(n, cells[0].get_text(" ", strip=True),
                                letter.get_text(strip=True).upper(),
                                [f"{int(v):02d}" for v in values], url)
        return payload if self._date_ok(payload, n) else None

    def _date_ok(self, payload: Dict[str, Any], n: int) -> bool:
        import os
        if payload["date"] or os.environ.get("REQUIRE_DATE", "1") == "0":
            return True
        log_warning(f"govisetha: draw {n} has no parsable date; NOT uploading")
        return False

    # ----------------------------------------------------------------- run
    def begin_run(self, client: NlbClient) -> None:
        res = client.get(f"{BASE}/results/{self.slug}")
        if res.kind != "ok":
            raise FetchError(f"results list: {res.kind} {res.error}")
        if "govisetha lottery results" not in res.text.lower():
            raise FetchError("results list does not look like the Govisetha page")
        soup = soup_of(res.text)
        table = soup.select_one("table.w0.tbl")
        if table is None:
            for t in soup.find_all("table"):
                txt = t.get_text(" ", strip=True).lower()
                if "draw/date" in txt and "results" in txt:
                    table = t
                    break
        if table is None:
            raise FetchError("Govisetha results table not found (layout change?)")
        self._rows = {}
        for tr in table.find_all("tr"):
            p = self._parse_row(tr)
            if p:
                self._rows[int(p["draw_number"])] = p
        if not self._rows:
            raise FetchError("no Govisetha rows could be parsed (layout change?)")

    def fetch(self, client: NlbClient, n: int) -> Optional[Dict[str, Any]]:
        if n in self._rows:
            return self._rows[n]
        if n > max(self._rows):
            return None                      # newer than the newest listed draw
        for url in self.candidate_urls(n):   # older gap: ask the draw's own page
            res = client.get(url)
            if res.kind == "missing":
                continue
            if res.kind == "error":
                raise FetchError(f"{url}: {res.error}")
            soup = soup_of(res.text)
            for tr in soup.find_all("tr"):
                p = self._parse_row(tr, expected=n)
                if p:
                    return p
        return None

    def parse(self, html: str, n: int, url: str):  # not used (fetch is overridden)
        return None

    def after_upload(self, store: Any, draws: List[int]) -> None:
        """Keep the existing 'govisetha-summary' document up to date (1 write, no read)."""
        store.set_merge(self, "govisetha-summary", {
            "lottery": self.name,
            "last_updated": firestore.SERVER_TIMESTAMP,
            "last_updated_iso": datetime.now().isoformat(),
            "last_updated_draws": draws[-5:],
            "total_draws_added": firestore.Increment(len(draws)),
            "all_time_added": firestore.ArrayUnion(draws),
        })
