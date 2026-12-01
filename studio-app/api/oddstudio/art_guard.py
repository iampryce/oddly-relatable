"""Spend guard for character-art generation (standalone: no imports from the studio, so it also runs as a one-off script).

Every call is priced BEFORE it is made; a character may spend at most CAP_USD in total (owner 2026-12-01), kept in a ledger
file next to the art. Prices are WaveSpeed's published ones for google/nano-banana-2.1/edit (read 2026-12-01; the page says
they may be outdated): 1k $0.036, 2k $0.054, 4k $0.1215, plus $0.0018 per reference image."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

CAP_USD = 1.00
MODEL = "google/nano-banana-2.1/edit"
RES_PRICE = {"1k": 0.036, "2k": 0.054, "4k": 0.1215}
PER_REF = 0.0018
MAX_REFS = 14


def estimate(resolution: str, n_refs: int) -> float:
    if resolution not in RES_PRICE:
        raise ValueError(f"resolution {resolution!r} not one of {', '.join(RES_PRICE)}")
    if n_refs > MAX_REFS:
        raise ValueError(f"at most {MAX_REFS} reference images")
    return round(RES_PRICE[resolution] + PER_REF * n_refs, 4)


class SpendRefused(RuntimeError):
    """The call would pass the character's cap (nothing was sent)."""


@dataclass
class Ledger:
    path: Path
    cap: float = CAP_USD
    calls: list = field(default_factory=list)

    @classmethod
    def load(cls, path, cap: float = CAP_USD) -> "Ledger":
        path = Path(path)
        return cls(path, cap, json.loads(path.read_text()).get("calls", []) if path.is_file() else [])

    @property
    def spent(self) -> float:
        return round(sum(c["usd"] for c in self.calls), 4)

    def check(self, usd: float) -> None:
        if self.spent + usd > self.cap + 1e-9:
            raise SpendRefused(f"refused: this call costs ${usd:.4f}, ${self.spent:.4f} is already spent and the cap is "
                               f"${self.cap:.2f} per character (nothing was sent)")

    def record(self, usd: float, **info) -> None:
        self.calls.append({"usd": usd, "at": time.strftime("%Y-%m-%d %H:%M:%S"), **info})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"cap_usd": self.cap, "spent_usd": self.spent, "calls": self.calls}, indent=1))
