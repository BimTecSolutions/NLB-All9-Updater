"""Firestore access, built to stay inside the free tier.

Per lottery per run:
  * latest draw  -> ONE ordered query with limit(1)  = 1 read
  * each new draw -> one create()                    = 1 write
No "does it exist?" reads, no collection scans (unless the ordering field is
missing from the data - see scripts/backfill_draw_number_int.py).
"""
from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

import firebase_admin
from firebase_admin import credentials, firestore
from google.api_core.exceptions import AlreadyExists

from .base import Lottery
from .textutil import log_warning

PARENT = "NLB_Results_All"


@dataclass
class Latest:
    number: int
    url: Optional[str]
    data: Dict[str, Any]


def _to_int(v: Any) -> Optional[int]:
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _load_credential():
    raw = (os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON")
           or os.environ.get("FIREBASE_SERVICE_ACCOUNT_BASE64")
           or os.environ.get("FIREBASE_CREDENTIALS") or "").strip()
    if raw:
        cleaned = raw.strip("'\"")
        if cleaned.startswith("{"):
            return credentials.Certificate(json.loads(cleaned))
        if os.path.exists(cleaned):
            return credentials.Certificate(cleaned)
        try:
            return credentials.Certificate(json.loads(base64.b64decode(cleaned, validate=True)))
        except Exception as e:  # noqa: BLE001
            raise RuntimeError("Firebase credential env var is neither JSON, a file "
                               f"path nor base64 JSON ({type(e).__name__})") from e
    path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") or "serviceAccountKey.json"
    if os.path.exists(path):
        return credentials.Certificate(path)
    raise RuntimeError("No Firebase credentials found. Set FIREBASE_SERVICE_ACCOUNT_JSON "
                       "(raw or base64 service-account JSON).")


class Store:
    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        if not firebase_admin._apps:
            firebase_admin.initialize_app(_load_credential())
        self.db = firestore.client()

    def collection(self, lot: Lottery):
        return (self.db.collection(PARENT)
                .document(lot.firestore_doc)
                .collection(lot.firestore_sub))

    def latest(self, lot: Lottery) -> Optional[Latest]:
        col = self.collection(lot)
        docs = list(col.order_by(lot.order_field, direction=firestore.Query.DESCENDING)
                    .limit(1).stream())
        if docs:
            data = docs[0].to_dict() or {}
            n = _to_int(data.get(lot.order_field))
            if n is not None:
                return Latest(n, data.get("url"), data)
        if not list(col.limit(1).stream()):
            return None  # genuinely empty
        # Data exists but nothing has a usable `order_field`: expensive fallback.
        log_warning(f"{lot.key}: no document has an integer '{lot.order_field}' - falling "
                    f"back to a FULL SCAN every run. Run scripts/backfill_draw_number_int.py.")
        best: Optional[Latest] = None
        for d in col.stream():
            data = d.to_dict() or {}
            n = _to_int(data.get(lot.order_field))
            if n is None:
                n = _to_int(data.get("draw_number"))
            if n is not None and (best is None or n > best.number):
                best = Latest(n, data.get("url"), data)
        return best

    def create(self, lot: Lottery, doc_id: str, data: Dict[str, Any]) -> bool:
        """True if written, False if it already existed (never overwrites)."""
        if self.dry_run:
            print(f"   [dry-run] would create {lot.firestore_doc}/{lot.firestore_sub}/{doc_id}")
            return True
        try:
            self.collection(lot).document(doc_id).create(data)
            return True
        except AlreadyExists:
            return False

    def set_merge(self, lot: Lottery, doc_id: str, data: Dict[str, Any]) -> None:
        if self.dry_run:
            print(f"   [dry-run] would merge-write {doc_id}")
            return
        self.collection(lot).document(doc_id).set(data, merge=True)
