"""Stop control, consent gating and agent action cutoff for AI glasses apps.

Beta, not certified. It controls only what is routed through it.
"""
from .controller import GlassesStopController
from .decision import GlassesDecision
from .states import GlassesEvent, GlassesState

__version__ = "0.1.0"
__all__ = ["GlassesStopController", "GlassesDecision", "GlassesState", "GlassesEvent", "__version__"]
