"""Footage providers. To add a source: subclass Provider in this package and list it in ALL.

A provider only *finds* footage and reports what the source says about it. Whether it may be used is decided by
rights.assess(); whether it is used is decided by the owner.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .base import Hit, Provider
from .coverr import Coverr
from .dailymotion import Dailymotion
from .archive import InternetArchive
from .stock import Pexels, Pixabay
from .wikimedia import Wikimedia
from .youtube import YouTube

ALL: dict[str, Provider] = {p.key: p for p in (Wikimedia(), InternetArchive(), Pexels(), Pixabay(), Coverr(), YouTube(), Dailymotion())}


def status() -> list[dict]:
    return [{"key": p.key, "name": p.name, "configured": p.configured(), "downloads": p.downloads, "needs": p.needs, "kind": p.kind,
             "note": p.note} for p in ALL.values()]
