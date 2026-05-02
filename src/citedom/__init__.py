# ABOUTME: Package init for citedom.
# ABOUTME: Exposes version and key public interfaces.

from citedom.engine import CitedomEngine, EngineResult

__version__ = "0.1.1"

__all__ = [
    "__version__",
    "CitedomEngine",
    "EngineResult",
]
