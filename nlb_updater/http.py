"""HTTP access to nlb.lk.

nlb.lk answers the first request of a session with a ~360 byte stub that
contains ``setCookie('name','value',n); location.reload()``.  We read the
cookie out of the stub, store it in the session and repeat the request, so a
plain ``requests`` call returns the real page (no Chrome needed).  Selenium is
an optional, budget-capped fallback for pages that really need JavaScript.
"""
from __future__ import annotations

import re
import os
import time
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

import requests

_COOKIE_PATTERNS = [
    re.compile(r"setCookie\s*\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]([^'\"]*)['\"]", re.I),
    re.compile(r"document\.cookie\s*=\s*['\"]([^=;'\"\s]+)=([^;'\"]*)", re.I),
]


class FetchError(RuntimeError):
    """The site could not be reached / returned something unusable."""


@dataclass
class Response:
    kind: str  # "ok" | "missing" (404) | "error"
    status: Optional[int] = None
    text: str = ""
    error: str = ""


def is_challenge(text: str) -> bool:
    if not text:
        return False
    low = text.lower()
    return len(text) < 2000 and ("setcookie(" in low or "document.cookie" in low)


class NlbClient:
    def __init__(self, timeout: int = 20, retries: int = 3,
                 min_interval: float = 0.25, selenium_budget: int = 0):
        self.timeout = timeout
        self.retries = retries
        self.min_interval = min_interval
        self._last = 0.0
        self.requests_made = 0
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.nlb.lk/",
        })
        self._selenium_budget = selenium_budget
        self._driver = None
        # Fail fast when nlb.lk is unreachable (e.g. blocks the runner's IP):
        # after this many transport failures in a row stop trying.
        self._net_fail_streak = 0
        self._max_net_fails = 4
        self._deadline = time.monotonic() + float(os.environ.get("RUN_DEADLINE_SECONDS", "300"))

    # ---------------------------------------------------------------- requests
    def _throttle(self) -> None:
        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()

    def _solve(self, url: str, stub: str) -> bool:
        for rx in _COOKIE_PATTERNS:
            m = rx.search(stub)
            if m:
                self.session.cookies.set(
                    m.group(1), m.group(2), domain=urlparse(url).hostname, path="/"
                )
                return True
        return False

    def _request(self, url: str) -> requests.Response:
        self._throttle()
        self.requests_made += 1
        r = self.session.get(url, timeout=(8, self.timeout), allow_redirects=True)
        for _ in range(2):  # at most two challenge rounds
            if r.status_code == 200 and is_challenge(r.text) and self._solve(url, r.text):
                self._throttle()
                self.requests_made += 1
                r = self.session.get(url, timeout=(8, self.timeout), allow_redirects=True)
            else:
                break
        return r

    def get(self, url: str) -> Response:
        last_err = ""
        for attempt in range(1, self.retries + 1):
            if self._net_fail_streak >= self._max_net_fails:
                return Response("error", None, error="nlb.lk unreachable (too many network failures)")
            if time.monotonic() > self._deadline:
                return Response("error", None, error="run deadline reached")
            try:
                r = self._request(url)
                self._net_fail_streak = 0
            except requests.RequestException as e:
                self._net_fail_streak += 1
                last_err = f"{type(e).__name__}: {e}"
            else:
                if r.status_code == 404:
                    return Response("missing", 404)
                if r.status_code == 200 and not is_challenge(r.text):
                    return Response("ok", 200, r.text)
                if r.status_code == 200:
                    last_err = "cookie challenge could not be solved"
                else:
                    last_err = f"HTTP {r.status_code}"
                    if r.status_code < 500 and r.status_code not in (408, 429):
                        return Response("error", r.status_code, error=last_err)
            if attempt < self.retries:
                time.sleep(min(2 ** (attempt - 1), 8))
        return Response("error", None, error=last_err)

    # ---------------------------------------------------------------- selenium
    @property
    def can_render(self) -> bool:
        return self._selenium_budget > 0

    def render(self, url: str, wait: float = 4.0) -> Optional[str]:
        """Render with headless Chrome (optional fallback, budget capped)."""
        if self._selenium_budget <= 0:
            return None
        self._selenium_budget -= 1
        try:
            if self._driver is None:
                from selenium import webdriver
                from selenium.webdriver.chrome.options import Options

                opts = Options()
                for a in ("--headless=new", "--no-sandbox", "--disable-dev-shm-usage",
                          "--disable-gpu", "--window-size=1920,1080"):
                    opts.add_argument(a)
                self._driver = webdriver.Chrome(options=opts)
                self._driver.set_page_load_timeout(45)
            self._driver.get(url)
            time.sleep(wait)
            html = self._driver.page_source
            return html if len(html) > 2000 else None
        except Exception as e:  # noqa: BLE001
            print(f"   selenium fallback failed: {e}")
            return None

    def close(self) -> None:
        try:
            self.session.close()
        finally:
            if self._driver is not None:
                try:
                    self._driver.quit()
                except Exception:  # noqa: BLE001
                    pass
                self._driver = None
