"""Compatibility import: keep all callers on the single maintained routing graph."""
import sys

from app.agents import assistant_graph

sys.modules[__name__] = assistant_graph
