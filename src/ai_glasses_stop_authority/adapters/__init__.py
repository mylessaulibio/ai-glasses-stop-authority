"""Adapter stubs for glasses brands, plus the terminal simulator.

Every brand adapter is a stub and is not tested on hardware.
"""
from .base import GlassesAdapter, StubAdapter
from .brilliant_labs import BrilliantLabsAdapter
from .even_g2 import EvenG2Adapter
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


def get_adapter(name: str):
    try:
        return ADAPTERS[name]()
    except KeyError:
        raise ValueError(f"unknown adapter '{name}'. Choose one of: {', '.join(ADAPTERS)}")


__all__ = ["GlassesAdapter", "StubAdapter", "SimulatorAdapter", "MemoMindAdapter", "EvenG2Adapter",
           "MentraOSAdapter", "BrilliantLabsAdapter", "ADAPTERS", "get_adapter"]
