"""Adapters for glasses brands, plus the terminal simulator.

Every brand adapter is a stub and is not tested on hardware, except the
Even Hub adapter, which reads the real Even Hub event schema and was checked
against the official Even Hub simulator. It is still not tested on hardware.
"""
from .base import GlassesAdapter, StubAdapter
from .brilliant_labs import BrilliantLabsAdapter
from .even_g2 import EvenG2Adapter
from .even_hub import EvenHubAdapter
from .memomind import MemoMindAdapter
from .mentraos import MentraOSAdapter
from .simulator import SimulatorAdapter

ADAPTERS = {
    "simulator": SimulatorAdapter,
    "memomind": MemoMindAdapter,
    "even-g2": EvenG2Adapter,
    "mentraos": MentraOSAdapter,
    "brilliant": BrilliantLabsAdapter,
}

# Adapters wired to a real SDK event schema. Kept apart from ADAPTERS so the
# demo's brand stub choices do not change.
SDK_ADAPTERS = {
    "even-hub": EvenHubAdapter,
}


def get_adapter(name: str):
    try:
        return ADAPTERS[name]()
    except KeyError:
        raise ValueError(f"unknown adapter '{name}'. Choose one of: {', '.join(ADAPTERS)}")


__all__ = ["GlassesAdapter", "StubAdapter", "SimulatorAdapter", "MemoMindAdapter", "EvenG2Adapter",
           "MentraOSAdapter", "BrilliantLabsAdapter", "EvenHubAdapter", "ADAPTERS", "SDK_ADAPTERS",
           "get_adapter"]
