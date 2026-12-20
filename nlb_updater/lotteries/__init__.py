"""Registry. To add a lottery: create a module with a Lottery subclass and list it here."""
from __future__ import annotations

from collections import OrderedDict
from typing import List, Optional, Sequence, Type

from ..base import Lottery
from .ada_sampatha import AdaSampatha
from .ayubo import Ayubo
from .dhana_nidhanaya import DhanaNidhanaya
from .govisetha import Govisetha
from .handahana import Handahana
from .mahajana_sampatha import MahajanaSampatha
from .mega_power import MegaPower
from .nlb_jaya import NLBJaya
from .suba_dawasak import SubaDawasak

_ALL: Sequence[Type[Lottery]] = (
    MahajanaSampatha, Govisetha, MegaPower, DhanaNidhanaya,
    SubaDawasak, Handahana, NLBJaya, AdaSampatha, Ayubo,
)

REGISTRY: "OrderedDict[str, Type[Lottery]]" = OrderedDict((c.key, c) for c in _ALL)


def build(keys: Optional[List[str]] = None) -> List[Lottery]:
    if not keys:
        return [cls() for cls in REGISTRY.values()]
    unknown = [k for k in keys if k not in REGISTRY]
    if unknown:
        raise SystemExit(f"Unknown lottery key(s): {', '.join(unknown)}. "
                         f"Known: {', '.join(REGISTRY)}")
    return [REGISTRY[k]() for k in keys]
