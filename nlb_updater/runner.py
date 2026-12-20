from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Sequence

from .base import Lottery
from .http import FetchError, NlbClient
from .textutil import log_warning


@dataclass
class Report:
    key: str
    latest: int | None = None
    uploaded: List[int] = field(default_factory=list)
    status: str = "ok"      # ok | fetch_error | error
    message: str = ""


def run_lottery(lot: Lottery, store: Any, client: NlbClient, max_new: int) -> Report:
    rep = Report(lot.key)
    try:
        latest = store.latest(lot)
        if latest is None:
            env_first = os.environ.get(f"FIRST_DRAW_{lot.key.upper().replace('-', '_')}")
            first = int(env_first) if env_first else lot.first_draw
            if first is None:
                rep.status, rep.message = "error", (
                    "collection is empty and no first draw configured "
                    f"(set FIRST_DRAW_{lot.key.upper().replace('-', '_')})")
                return rep
            n = first
            print(f"   collection empty, starting at {first}")
        else:
            rep.latest = latest.number
            lot.learn_url_style(latest.url)
            n = latest.number + 1
            print(f"   latest stored: {latest.number}")

        lot.begin_run(client)

        misses = attempts = 0
        while misses < lot.max_misses and attempts < max_new:
            attempts += 1
            payload = lot.fetch(client, n)
            if payload is None:
                misses += 1
                n += 1
                continue
            misses = 0
            if store.create(lot, lot.doc_id(n), payload):
                rep.uploaded.append(n)
                print(f"   NEW draw {n} uploaded")
            else:
                print(f"   draw {n} already existed - left unchanged")
            n += 1

        if rep.uploaded:
            lot.after_upload(store, rep.uploaded)
        else:
            print("   up to date")
    except FetchError as e:
        rep.status, rep.message = "fetch_error", str(e)
        log_warning(f"{lot.key}: NLB fetch problem: {e}")
    except Exception as e:  # noqa: BLE001
        rep.status, rep.message = "error", f"{type(e).__name__}: {e}"
        print(f"::error::{lot.key}: {rep.message}")
    return rep


def run_all(lots: Sequence[Lottery], store: Any, client: NlbClient, max_new: int) -> List[Report]:
    reports = []
    for lot in lots:
        print(f"::group::{lot.name}")
        reports.append(run_lottery(lot, store, client, max_new))
        print("::endgroup::")
    return reports


def exit_code(reports: Sequence[Report]) -> int:
    """Fail on real errors, or if NLB was unreachable for every lottery."""
    if any(r.status == "error" for r in reports):
        return 1
    if reports and all(r.status == "fetch_error" for r in reports):
        return 1
    return 0


_COMPARE = ("symbol", "numbers", "main_result", "sunday_bonus", "sunday_bonus_numbers")


def verify(lots: Sequence[Lottery], store: Any, client: NlbClient) -> int:
    """Re-scrape each lottery's latest stored draw and diff it with Firestore."""
    bad = 0
    for lot in lots:
        latest = store.latest(lot)
        if latest is None:
            print(f"{lot.key:18} (empty collection)")
            continue
        lot.learn_url_style(latest.url)
        try:
            lot.begin_run(client)
            fresh = lot.fetch(client, latest.number)
        except Exception as e:  # noqa: BLE001
            print(f"{lot.key:18} draw {latest.number}: FETCH FAILED ({e})")
            bad += 1
            continue
        if fresh is None:
            print(f"{lot.key:18} draw {latest.number}: NOT PARSED from site")
            bad += 1
            continue
        diffs: Dict[str, Any] = {k: (latest.data.get(k), fresh.get(k))
                                 for k in _COMPARE
                                 if k in latest.data and latest.data.get(k) != fresh.get(k)}
        old_iso, new_iso = str(latest.data.get("date_iso", ""))[:10], str(fresh.get("date_iso", ""))[:10]
        if old_iso and old_iso != new_iso:
            diffs["date_iso"] = (old_iso, new_iso)
        if diffs:
            bad += 1
            print(f"{lot.key:18} draw {latest.number}: MISMATCH {diffs}")
        else:
            print(f"{lot.key:18} draw {latest.number}: OK")
        time.sleep(0.2)
    return 1 if bad else 0
