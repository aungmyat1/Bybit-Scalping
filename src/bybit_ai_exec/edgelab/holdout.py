"""Sealed holdout window registry, ported from ag-edgelab's non-renewable OOS
window discipline.

A window is UNSEEN until it is opened once. Opening is an append-only,
hash-chained JSONL event carrying a UTC timestamp and the spec hash that
opened it. A second open of the same window is refused: once read, a window
is never fresh again for that spec or any descendant.

For B1 the only genuinely unseen window is forward time after the D16 start
(docs/01-charter/DECISIONS.md D16). All history in data/BTCUSDT_240m_bars.csv
has been read many times (backtest, walk-forward, PBO, this diagnosis), so it
is registered as SEEN, never as a holdout. See B1_FORWARD_WINDOW below.

This module does not create a registry file in the repository by itself.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

UNSEEN = "UNSEEN"
OPENED = "OPENED"
SEEN = "SEEN"  # registered as already read; never a holdout

GENESIS = "0" * 64

B1_FORWARD_WINDOW = {
    "window_id": "B1_FORWARD_AFTER_D16",
    "start": "first H4 bar opening strictly after the final freeze_utc, and "
             "only once D16's conditions hold (not yet started)",
    "end": "the D14 cap (PROPOSED: 24 months, one recorded extension)",
    "note": "The only unseen window B1 has. Historical bars are SEEN.",
}
B1_HISTORY_WINDOW = {
    "window_id": "B1_HISTORY_2020_07_12_TO_DATA_END",
    "note": "Read by every B1 backtest, walk-forward, PBO and diagnosis. SEEN.",
}


class HoldoutError(RuntimeError):
    pass


def _now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class HoldoutRegistry:
    def __init__(self, path, *, clock=_now):
        self.path = Path(path)
        self._clock = clock

    def events(self):
        if not self.path.exists():
            return []
        out = []
        prev = GENESIS
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            ev = json.loads(line)
            body = {k: v for k, v in ev.items() if k != "sha256"}
            if ev.get("prev_sha256") != prev:
                raise HoldoutError("registry chain broken (prev hash mismatch)")
            if hashlib.sha256(_canon(body)).hexdigest() != ev.get("sha256"):
                raise HoldoutError("registry chain broken (event hash mismatch)")
            prev = ev["sha256"]
            out.append(ev)
        return out

    def _append(self, body):
        evs = self.events()
        body["prev_sha256"] = evs[-1]["sha256"] if evs else GENESIS
        body["at_utc"] = self._clock()
        body["sha256"] = hashlib.sha256(_canon(body)).hexdigest()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(body, sort_keys=True) + "\n")
        return body

    def status(self, window_id):
        state = None
        for ev in self.events():
            if ev["window_id"] != window_id:
                continue
            if ev["event"] == "REGISTER":
                state = ev["initial"]
            elif ev["event"] == "OPEN":
                state = OPENED
        if state is None:
            raise HoldoutError(f"unknown window {window_id}")
        return state

    def register(self, window_id, *, initial=UNSEEN, note=""):
        if initial not in (UNSEEN, SEEN):
            raise HoldoutError("initial state must be UNSEEN or SEEN")
        if any(e["window_id"] == window_id for e in self.events()):
            raise HoldoutError(f"window {window_id} already registered")
        return self._append({"event": "REGISTER", "window_id": window_id,
                             "initial": initial, "note": note})

    def open(self, window_id, *, spec_sha256, opener):
        state = self.status(window_id)
        if state == SEEN:
            raise HoldoutError(f"window {window_id} is SEEN; it is not a holdout")
        if state == OPENED:
            raise HoldoutError(f"window {window_id} already opened; refusing a "
                               f"second open")
        if not spec_sha256 or len(spec_sha256) != 64:
            raise HoldoutError("spec_sha256 must be a 64-hex digest")
        return self._append({"event": "OPEN", "window_id": window_id,
                             "spec_sha256": spec_sha256, "opener": opener})


def _canon(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
