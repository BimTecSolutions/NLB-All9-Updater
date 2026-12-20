"""CLI:  python -m nlb_updater [--only a,b] [--dry-run] [--verify] [--list]"""
from __future__ import annotations

import argparse
import os
import sys
import time

from .http import NlbClient
from .lotteries import REGISTRY, build
from .runner import exit_code, run_all, verify
from .store import Store


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="nlb_updater")
    p.add_argument("--only", help="comma separated lottery keys (default: all)")
    p.add_argument("--dry-run", action="store_true", help="read Firestore, never write")
    p.add_argument("--verify", action="store_true",
                   help="re-scrape each lottery's latest stored draw and compare (read-only)")
    p.add_argument("--list", action="store_true", help="list lottery keys and exit")
    p.add_argument("--max-new", type=int,
                   default=int(os.environ.get("MAX_NEW_DRAWS_PER_RUN", "10")))
    args = p.parse_args(argv)

    if args.list:
        for k, cls in REGISTRY.items():
            print(f"{k:20} {cls.name}")
        return 0

    keys = [k.strip() for k in args.only.split(",") if k.strip()] if args.only else None
    lots = build(keys)

    budget = 0
    if os.environ.get("ENABLE_SELENIUM") == "1":
        budget = int(os.environ.get("MAX_SELENIUM_FETCHES", "3"))
    client = NlbClient(selenium_budget=budget)
    started = time.time()
    try:
        store = Store(dry_run=args.dry_run or args.verify)
        if args.verify:
            return verify(lots, store, client)
        reports = run_all(lots, store, client, args.max_new)
    finally:
        client.close()

    print("\n=== summary ===")
    for r in reports:
        extra = f" new={r.uploaded}" if r.uploaded else ""
        msg = f" ({r.message})" if r.message else ""
        print(f"{r.key:20} {r.status:12} latest={r.latest}{extra}{msg}")
    print(f"{client.requests_made} HTTP requests, {time.time() - started:.1f}s")
    return exit_code(reports)


if __name__ == "__main__":
    sys.exit(main())
