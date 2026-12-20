"""One-time migration: add an integer `draw_number_int` to old documents.

The updater finds the latest draw with ONE ordered query, which only sees
documents that have an integer ordering field.  Mega Power (and possibly old
Govisetha / Mahajana documents) only stored `draw_number` as a string.

Cost: one read per document in the collection + one write per document that
needs fixing.  Dry-run by default; pass --apply to write.  Run it per lottery
if your collections are large (free tier = 20k writes/day).

    python scripts/backfill_draw_number_int.py mega-power            # preview
    python scripts/backfill_draw_number_int.py mega-power --apply
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nlb_updater.lotteries import REGISTRY, build  # noqa: E402
from nlb_updater.store import Store  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("keys", nargs="+", choices=list(REGISTRY))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    store = Store()
    for lot in build(args.keys):
        field = lot.order_field
        col = store.collection(lot)
        batch, pending, scanned, fixed = store.db.batch(), 0, 0, 0
        for doc in col.select(["draw_number", field]).stream():
            scanned += 1
            data = doc.to_dict() or {}
            if isinstance(data.get(field), int):
                continue
            try:
                value = int(str(data.get("draw_number")).strip())
            except (TypeError, ValueError):
                continue  # e.g. summary documents
            fixed += 1
            if args.apply:
                batch.update(doc.reference, {field: value})
                pending += 1
                if pending >= 400:
                    batch.commit()
                    batch, pending = store.db.batch(), 0
        if args.apply and pending:
            batch.commit()
        verb = "updated" if args.apply else "would update"
        print(f"{lot.key}: scanned {scanned}, {verb} {fixed} document(s) with {field}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
