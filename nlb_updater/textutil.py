from __future__ import annotations

import re

from bs4 import BeautifulSoup


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def soup_of(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def html_to_text(html: str) -> str:
    soup = soup_of(html)
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return normalize(soup.get_text(" ", strip=True))


def draw_header_re(n: int) -> "re.Pattern[str]":
    """'Draw No: 6296' / 'Draw Number 0123' (leading zeros tolerated)."""
    return re.compile(
        rf"(?:Draw|Lottery)\s*(?:No|Number)?\.?\s*:?\s*0*{n}(?!\d)", re.I
    )


def mentions_draw(text: str, n: int) -> bool:
    return re.search(rf"(?<!\d)0*{n}(?!\d)", text) is not None


def log_warning(msg: str) -> None:
    # GitHub Actions turns this into a yellow annotation on the run page.
    print(f"::warning::{msg}")
