"""Video engine adapters (see engines.py). Every price, limit and terms status here is DATA with its source and date.

Registered on import of engines.engines(). Adding an engine = one class here plus its tests; nothing else changes.
"""
from __future__ import annotations

from .engines import Adapter, Capabilities, Price, Terms, register  # noqa: F401  (the adapters follow in later commits)
