"""Offline tests on SYNTHETIC pages that imitate the layouts the old scripts parsed.

They prove the parsing/runner logic, not that nlb.lk still looks like this -
use `python -m nlb_updater --verify` against the live site for that.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

import pytest

from nlb_updater.dates import find_date
from nlb_updater.http import NlbClient, Response, is_challenge
from nlb_updater.lotteries import build
from nlb_updater.runner import exit_code, run_lottery
from nlb_updater.store import Latest

PAD = "<p>filler text for length</p>" * 20


def page(body: str) -> str:
    return f"<html><body>{body}{PAD}</body></html>"


def L(key):
    return build([key])[0]


# ------------------------------------------------------------------ dates
def test_dates():
    assert find_date("Date: Tuesday September 01, 2026 x").display == "September 1, 2026"
    assert find_date("Draw Date: 2026-09-15").iso_date == "2026-09-15"
    assert find_date("nothing here") is None
    assert find_date("Sept 5, 2026").iso_date == "2026-09-05"


# ---------------------------------------------------------------- parsers
def test_mahajana():
    html = page("Draw No: 6296 Date: Friday September 25, 2026 W 3 7 4 5 3 7")
    r = L("mahajana-sampatha").parse(html, 6296, "u")
    assert r["symbol"] == "W" and r["numbers"] == ["03", "07", "04", "05", "03", "07"]
    assert r["date_iso"] == "2026-09-25" and r["draw_number_int"] == 6296
    assert L("mahajana-sampatha").parse(html, 6297, "u") is None


def test_mega_power():
    r = L("mega-power").parse(page("Draw No: 120 Date: September 3, 2026 V 24 03 18 29 71"), 120, "u")
    assert r["numbers"] == ["24", "03", "18", "29", "71"] and r["draw_number"] == "120"


def test_suba_with_and_without_promo():
    lot = L("suba-dawasak")
    a = lot.parse(page("Draw 0442 Date: Tuesday September 01, 2026 LEO 12 34 56 Promotional Draw 1 2 3 4"),
                  442, "u")
    assert a["main_result"]["zodiac"] == "LEO" and a["has_promotional_draw"]
    assert a["date_iso"] == "2026-09-01T00:00:00"
    b = lot.parse(page("Draw 0443 Date: Tuesday September 08, 2026 ARIES 01 02 03"), 443, "u")
    assert not b["has_promotional_draw"] and "promotional_draw" not in b
    assert lot.doc_id(443) == "suba-dawasak_0443"


def test_handahana():
    r = L("handahana").parse(page("Draw 0100 Date: September 25, 2026 GEMINI 5 12 100 7"), 100, "u")
    assert r["main_result"]["numbers"] == ["05", "12", "100", "07"]


def test_ada():
    r = L("ada-sampatha").parse(page("Date: September 25, 2026 1 2 3 4 5 6 7 8 9 K"), 55, "u")
    assert r["main_result"]["row_3"] == ["6", "7", "8", "9"] and r["main_result"]["letter"] == "K"


def test_jaya_with_bonus():
    r = L("nlb-jaya").parse(
        page("Draw No: 0123 Date: Sunday September 27, 2026 B 1 2 3 4 Sunday Bonus: 5 6 7 8"), 123, "u")
    assert r["symbol"] == "B" and r["numbers_int"] == [1, 2, 3, 4]
    assert r["has_sunday_bonus"] and r["sunday_bonus_numbers_int"] == [5, 6, 7, 8]


def test_dhana_block():
    html = page('<div class="lresult"><h1>Dhana Nidhanaya</h1><p>Draw No.: 2341</p>'
                '<p>Date: 2026-09-15</p><ol class="B"><li class="Letter">x</li>'
                '<li>26</li><li>42</li><li>71</li><li>5</li></ol></div>')
    r = L("dhana-nidhanaya").parse(html, 2341, "u")
    assert r["symbol"] == "X" and r["numbers"] == ["26", "42", "71", "05"]
    assert r["date"] == "September 15, 2026"


def test_missing_date_is_not_uploaded():
    assert L("mega-power").parse(page("Draw No: 120 V 24 03 18 29 71"), 120, "u") is None


GOV_ROW = ('<tr><td><b>{n}</b> Monday September 14, 2026 <a href="/results/govisetha/{n}">more</a></td>'
           '<td><ul><li title="Letter">q</li><li title="Number-1">1</li><li title="Number-2">22</li>'
           '<li title="Number-3">3</li><li title="Number-4">44</li></ul></td></tr>')


def test_govisetha_list():
    lot = L("govisetha")

    class C:
        def get(self, url):
            html = ("<h1>Govisetha Lottery Results</h1><table class='w0 tbl'>"
                    + GOV_ROW.format(n=4552) + GOV_ROW.format(n=4551) + "</table>")
            return Response("ok", 200, html)

    lot.begin_run(C())
    r = lot.fetch(C(), 4552)
    assert r["symbol"] == "Q" and r["numbers"] == ["01", "22", "03", "44"]
    assert r["date"] == "September 14, 2026" and r["date_iso"] == "2026-09-14"
    assert lot.fetch(C(), 4553) is None


# ------------------------------------------------------- cookie challenge
def test_challenge_is_solved(monkeypatch):
    calls = {"n": 0}

    class R:
        def __init__(self, status, text):
            self.status_code, self.text = status, text

    client = NlbClient(min_interval=0, retries=1)

    def fake_get(url, **kw):
        calls["n"] += 1
        if "human" not in client.session.cookies.get_dict():
            return R(200, "<script>setCookie('human','abc123',1);location.reload();</script>")
        return R(200, "<html>" + "x" * 3000 + "</html>")

    monkeypatch.setattr(client.session, "get", fake_get)
    res = client.get("https://www.nlb.lk/results/x/1")
    assert res.kind == "ok" and calls["n"] == 2
    assert is_challenge("<script>setCookie('a','b',1)</script>")


# ------------------------------------------------------------------ runner
@dataclass
class FakeStore:
    latest_n: int
    created: Dict[str, dict] = None

    def __post_init__(self):
        self.created = {}

    def latest(self, lot):
        return Latest(self.latest_n, f"https://www.nlb.lk/results/{lot.slug}/{self.latest_n}", {})

    def create(self, lot, doc_id, data):
        if doc_id in self.created:
            return False
        self.created[doc_id] = data
        return True

    def set_merge(self, *a, **k):
        pass


class FakeClient:
    """Serves Mahajana pages for draws <= published, 404 otherwise."""
    can_render = False

    def __init__(self, published):
        self.published = published

    def get(self, url):
        n = int(url.rstrip("/").rpartition("/")[2])
        if n > self.published:
            return Response("missing", 404)
        return Response("ok", 200, page(f"Draw No: {n} Date: September 25, 2026 W 3 7 4 5 3 7"))


def test_runner_uploads_only_new_draws():
    store = FakeStore(6295)
    rep = run_lottery(L("mahajana-sampatha"), store, FakeClient(6297), max_new=10)
    assert rep.uploaded == [6296, 6297] and rep.status == "ok"
    assert set(store.created) == {"mahajana-sampatha-6296", "mahajana-sampatha-6297"}


def test_runner_up_to_date_writes_nothing():
    store = FakeStore(6297)
    rep = run_lottery(L("mahajana-sampatha"), store, FakeClient(6297), max_new=10)
    assert rep.uploaded == [] and store.created == {}


def test_exit_codes():
    from nlb_updater.runner import Report
    assert exit_code([Report("a"), Report("b", status="fetch_error")]) == 0
    assert exit_code([Report("a", status="fetch_error"), Report("b", status="fetch_error")]) == 1
    assert exit_code([Report("a", status="error")]) == 1


def test_ayubo_and_unpublished_page():
    lot = L("ayubo")
    ok = page("Draw No: 0030 Date: Monday November 16, 2026 K 1 2 3 4 Prize Structure 9 9 9 9 Z")
    r = lot.parse(ok, 30, "u")
    assert r["main_result"] == {"letter": "K", "numbers": ["1", "2", "3", "4"],
                                "numbers_int": [1, 2, 3, 4]}
    assert r["date_iso"] == "2026-11-16T00:00:00" and lot.doc_id(30) == "ayubo_0030"
    assert lot.parse(ok, 31, "u") is None      # page shows draw 30, so 31 is unpublished
