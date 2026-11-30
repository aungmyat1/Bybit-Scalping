"""Shared Setup type for rule adapters.

Kept separate from the harness so strategy modules can import it without
importing the harness, which lives outside the package.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Setup:
    side: str
    entry: Decimal
    stop: Decimal
    target: Decimal

    @property
    def stop_distance(self):
        return abs(self.entry - self.stop)

    @property
    def reward_distance(self):
        return abs(self.target - self.entry)

    @property
    def rr(self):
        dist = self.stop_distance
        return self.reward_distance / dist if dist else Decimal("0")
