"""Administrative + spatial instance graph builder."""

from .config import BuildConfig
from .pipeline import build_graph

__all__ = ["BuildConfig", "build_graph"]
