"""Base class every lottery module extends."""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Tuple

from .dates import DrawDate, find_date
from .http import NlbClient
from .textutil import html_to_text, log_warning, mentions_draw


class Lottery:
    # --- identity / Firestore layout (must match what the app already reads)
    key: str = ""                 # CLI name
    slug: str = ""                # nlb.lk /results/<slug>/<n>
    name: str = ""
    firestore_doc: str = ""       # NLB_Results_All/<doc>/<sub>/<doc_id>
    firestore_sub: str = ""
    order_field: str = "draw_number"   # INTEGER field used for the 1-read "latest" query
    first_draw: Optional[int] = None   # only used if the collection is empty
    max_misses: int = 1                # unpublished draws in a row before stopping
    iso_style: str = "date"            # "date" -> 2026-09-25 | "datetime" -> 2026-09-25T00:00:00
    bases: Tuple[str, ...] = ("https://www.nlb.lk", "https://r.nlb.lk")

    def __init__(self) -> None:
        self._learned: Optional[Tuple[str, bool]] = None  # (url prefix, padded?)

    # ------------------------------------------------------------ to override
    def doc_id(self, n: int) -> str:
        raise NotImplementedError

    def parse(self, html: str, n: int, url: str) -> Optional[Dict[str, Any]]:
        """Return the Firestore payload for draw n, or None if not on the page."""
        raise NotImplementedError

    def begin_run(self, client: NlbClient) -> None:
        """Hook called once per run before probing."""

    def after_upload(self, store: Any, draws: List[int]) -> None:
        """Hook called once per run after new draws were written."""

    # --------------------------------------------------------------- URLs
    def learn_url_style(self, url: Optional[str]) -> None:
        """Copy host + padded/plain style from the latest stored document."""
        if not url or f"/results/{self.slug}/" not in url:
            return
        prefix, _, last = url.rstrip("/").rpartition("/")
        if last.isdigit():
            self._learned = (prefix, len(last) >= 4 and last.startswith("0"))

    def candidate_urls(self, n: int) -> List[str]:
        padded, plain = f"{n:04d}", str(n)
        if self._learned:
            prefix, use_padded = self._learned
            return [f"{prefix}/{padded if use_padded else plain}"]
        urls = [f"{b}/results/{self.slug}/{v}" for b in self.bases for v in (plain, padded)]
        return list(dict.fromkeys(urls))

    # ------------------------------------------------------------- dates
    def find_date(self, text: str, n: int) -> Tuple[bool, Optional[DrawDate]]:
        """(usable, date). usable=False means: do not upload this draw."""
        d = find_date(text)
        if d is None and os.environ.get("REQUIRE_DATE", "1") != "0":
            log_warning(f"{self.key}: draw {n} has results but no draw date could be "
                        f"found; NOT uploading (set REQUIRE_DATE=0 to allow).")
            return False, None
        return True, d

    def date_fields(self, d: Optional[DrawDate]) -> Tuple[str, str]:
        if d is None:
            return "", ""
        return d.display, (d.iso_datetime if self.iso_style == "datetime" else d.iso_date)

    # ------------------------------------------------------------- fetching
    def fetch(self, client: NlbClient, n: int) -> Optional[Dict[str, Any]]:
        """Fetch + parse draw n. None = not published (yet)."""
        for url in self.candidate_urls(n):
            res = client.get(url)
            if res.kind == "missing":
                continue
            if res.kind == "error":
                from .http import FetchError
                raise FetchError(f"{url}: {res.error}")
            payload = self.parse(res.text, n, url)
            if payload:
                return payload
            text = html_to_text(res.text)
            if mentions_draw(text, n) and client.can_render:
                rendered = client.render(url)
                if rendered:
                    payload = self.parse(rendered, n, url)
                    if payload:
                        return payload
            elif mentions_draw(text, n) and self._looks_published(text, n):
                # NLB serves an empty page for a draw that is not drawn yet, so this
                # is normal and not a warning. Real layout changes show up as
                # `--verify` failures or as an unparsed *latest* draw.
                print(f"  note: {self.key}: draw {n} page has no results yet -> {url}")
        return None

    @staticmethod
    def _looks_published(text: str, n: int) -> bool:
        import re
        return re.search(rf"(?:Draw|Lottery)\s*(?:No|Number)?\.?\s*:?\s*0*{n}(?!\d)",
                         text, re.I) is not None
