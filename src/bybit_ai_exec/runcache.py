"""Content-keyed result cache for B1 simulations (T-E3).
The 27 grid cells are simulated three times per symbol: once by `b1_grid`, once
by `aligned_block_returns` for the PBO, and once per walk-forward fold. The
results are deterministic functions of (bars, parameters, cost model, code), so
they can be stored and reused.

What makes a cache safe here is the key. It is a hash of:

- the **data content**, not the file name, so a refreshed CSV with the same name
  is a different key;
- the **window content**, the digest of the exact bar slice being simulated, so
  two windows of the same outer dataset cannot collide. The outer hash alone
  was the round-3 check 9 failure: a 3,000-bar train window and a different
  3,000-bar window shared a key, and the walk-forward returned 180 pooled
  cached trades against 125 uncached;
- the **code version**, taken from the source files that define the simulation,
  so an edit to the rule invalidates every entry;
- the **parameters** and the **cost model**, so a different cell or a different
  fee schedule is a different key.

A cache that is keyed on any less than that will eventually return a result for
a question that was not asked. That is worse than being slow.

Three rules the card sets, and this module enforces:

1. **A cache hit appends no ledger row.** The cache is a memo, not a record. The
   ledger is the record, and it is written by the caller, not here.
2. **"Cells simulated in this invocation" and "trials in the search history"
   are different numbers.** `RunCache.search_size()` counts the distinct keys
   this invocation asked for. A deflation must use the *campaign* count from the
   ledger, not this one, and the two are reported separately so a subset view is
   never presented as a smaller search.
3. **A subset of the 27 cells is a view of the 27-cell search.** `SEARCH_SIZE`
   names the declared grid; it is the ledger, never this counter, that supplies
   the deflation count.

The cache directory is git-ignored. Nothing here reads the network, the order
path or a credential.
"""
from __future__ import annotations

import hashlib
import json
import os
from decimal import Decimal
from pathlib import Path

# The declared B1 grid: 3 entry x 3 exit x 3 EMA. It is a *label* for the
# search, never a count a deflation may use.
#
# The Checker's finding was that this constant was metadata, not enforcement:
# nothing checked that a run which reported 27 actually ran 27 cells. The cache
# therefore records the cells it was asked for, and `search_size()` reports the
# number actually simulated. AM-1 goes further: a subset view is a view of a
# search whose size comes from the **ledger**, so this constant is reported as
# `declared_search_size` and is explicitly not the deflation input.
SEARCH_SIZE = 27

# The source files whose content defines a simulation result. An edit to any of
# them must invalidate the cache, so their bytes are part of the key.
CODE_FILES = (
    "src/bybit_ai_exec/b1_walkforward.py",
    "src/bybit_ai_exec/strategy/trend_following.py",
    "src/bybit_ai_exec/costs.py",
    # The Checker's finding: `backtest_trend` defines the reference simulation
    # the cached results are compared against, so an edit there must invalidate
    # the cache too. Omitting it meant a changed reference could be checked
    # against stale cached output and still agree.
    "scripts/backtest_trend.py",
    # FD-1a (D34). `scripts/funnel_stages.py` defines the stage 1-2 tables, and
    # it is cached by this module like any other simulation; it was omitted from
    # the key on the first cut, so an edit to the scoring would have been served
    # from stale cache. Adding these invalidates the existing entries once, which
    # is a recompute and not a correctness change: the cache directory is
    # git-ignored and holds no result that is not reproducible from the code.
    "scripts/funnel_stages.py",
    "src/bybit_ai_exec/edgelab/stage1.py",
    "src/bybit_ai_exec/edgelab/stage2.py",
)

DEFAULT_CACHE_DIR = "var/runcache"


class RunCacheError(RuntimeError):
    """The cache cannot be used as configured."""


def _sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def file_sha256(path):
    """Content hash of a file, or None when it does not exist."""
    path = Path(path)
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Canonical per-trade records
#
# The grid used to cache summary statistics only, so two consumers could not
# share a trade list and every summary had to be recomputed or trusted. The
# Checker's check 8 asked for reusable canonical per-trade records with exact
# Decimal values, summaries derived from them, and reuse across the grid, the
# walk-forward/PBO and the report.
#
# A record is a JSON object whose values are strings, so a mean R read back is
# the same Decimal that was written. Round-tripping through float would change
# the last digit of a mean, and a cache that returns a slightly different number
# is a second implementation rather than a cache.
# ---------------------------------------------------------------------------

# Fields carried as Decimal, so the exact value survives the round trip.
TRADE_DECIMAL_FIELDS = ("r", "stop_frac", "entry", "stop", "exit_price",
                        "cost_r", "risk", "gross_r")
# Fields carried as UTC timestamps.
TRADE_TIME_FIELDS = ("entry_utc", "exit_utc")
# Fields carried as integers.
TRADE_INT_FIELDS = ("bars_held", "entry_index", "exit_index")


def trades_to_json(trades):
    """Serialise trade records, tuples or bare Decimals without losing precision."""
    out = []
    for trade in trades:
        if isinstance(trade, dict):
            encoded = {}
            for key, value in trade.items():
                if value is None:
                    continue
                if key in TRADE_DECIMAL_FIELDS:
                    encoded[key] = {"decimal": str(value)}
                elif key in TRADE_TIME_FIELDS:
                    encoded[key] = {"utc": value.isoformat()}
                elif key in TRADE_INT_FIELDS:
                    encoded[key] = {"int": int(value)}
                else:
                    encoded[key] = {"raw": value}
            out.append(encoded)
        elif isinstance(trade, tuple):
            out.append({"entry_index": {"int": int(trade[0])},
                        "r": {"decimal": str(trade[1])}})
        else:
            out.append({"r": {"decimal": str(trade)}})
    return out


def trades_from_json(payload):
    """Rebuild trade records from the cache, restoring Decimal and datetime."""
    from datetime import datetime

    out = []
    for item in payload:
        if not isinstance(item, dict):
            raise RunCacheError("a cached trade record must be an object")
        decoded = {}
        for key, wrapper in item.items():
            if isinstance(wrapper, dict) and "decimal" in wrapper:
                decoded[key] = Decimal(wrapper["decimal"])
            elif isinstance(wrapper, dict) and "utc" in wrapper:
                decoded[key] = datetime.fromisoformat(wrapper["utc"])
            elif isinstance(wrapper, dict) and "int" in wrapper:
                decoded[key] = int(wrapper["int"])
            elif isinstance(wrapper, dict) and "raw" in wrapper:
                decoded[key] = wrapper["raw"]
            else:
                raise RunCacheError(f"cached trade field {key!r} has no tag")
        out.append(decoded)
    return out


def code_version(root):
    """A hash over the source files that define a simulation result.

    A missing file is an error rather than a silent skip: a cache key that
    cannot see part of the code is a key that will not invalidate when that part
    changes.
    """
    root = Path(root)
    digest = hashlib.sha256()
    for relative in CODE_FILES:
        path = root / relative
        content = file_sha256(path)
        if content is None:
            raise RunCacheError(f"code file missing from the key: {relative}")
        digest.update(relative.encode("utf-8"))
        digest.update(content.encode("ascii"))
    return digest.hexdigest()


def cache_key(*, data_sha256, code_sha256, params, cost_model_version,
              window_sha256=None):
    """The identity of one cached result.

    Every component is required. A key built from a subset would collide across
    a change in the missing component, which is the failure mode this exists to
    prevent.

    `window_sha256` identifies **the bars actually simulated**, not the file
    they came from. The Checker's round-3 check 9 failed because the key carried
    only the outer dataset hash: a walk-forward train window and a test window,
    and two different windows of the same length, all shared a key and reused
    each other's trades (29 trades returned for a window whose fresh answer was
    28; 180 pooled trades cached against 125 uncached). The outer hash says
    which file the bars came from; it cannot say which slice was used. The
    window digest is therefore required, and callers pass
    `window_digest(bars)`.
    """
    for name, value in (("data_sha256", data_sha256),
                        ("code_sha256", code_sha256),
                        ("cost_model_version", cost_model_version),
                        ("window_sha256", window_sha256)):
        if not value:
            raise RunCacheError(f"{name} is required for a cache key")
    if not params:
        raise RunCacheError("params are required for a cache key")
    blob = json.dumps(
        {"cost_model_version": str(cost_model_version),
         "code_sha256": str(code_sha256),
         "data_sha256": str(data_sha256),
         "window_sha256": str(window_sha256),
         "params": sorted((str(k), str(v)) for k, v in dict(params).items())},
        sort_keys=True, separators=(",", ":")).encode("utf-8")
    return _sha256_bytes(blob)


def window_digest(bars):
    """A content hash of the exact bar slice a simulation is about to read.

    Two windows with identical bars hash the same, so a genuine reuse still
    hits; two windows with different bars hash differently, so a collision is
    impossible without a hash collision. Timestamps are included because the
    rule reads bar times (the walk-forward's window boundaries) and two
    identical price paths at different times are not the same simulation.

    The digest is over the *input*, never over the result: it must be
    computable before the simulation runs, or it cannot key a miss.
    """
    digest = hashlib.sha256()
    digest.update(f"n={len(bars)}\n".encode("ascii"))
    for bar in bars:
        digest.update(
            f"{bar.open_utc.isoformat()}|{bar.open}|{bar.high}|{bar.low}|"
            f"{bar.close}\n".encode("ascii"))
    return digest.hexdigest()


class RunCache:
    """A directory of JSON results, keyed by `cache_key`.

    `enabled=False` makes every `get` miss and every `put` a no-op, so a caller
    can run with the cache off without a second code path.

    `consumer` labels each access so a hit count can be reported per caller
    (grid, walk-forward, PBO, report). A total hit count cannot show which
    consumer is actually reusing anything, and the Checker's check 8 was
    precisely that the report recorded no hits at all.
    """

    def __init__(self, directory=None, *, enabled=True):
        self.directory = Path(directory or DEFAULT_CACHE_DIR)
        self.enabled = bool(enabled)
        self.hits = 0
        self.misses = 0
        # Every distinct key this cache was asked about, hit or miss. The count
        # is the number of cells actually simulated, which is what a deflation
        # must use — not a constant.
        self._keys = set()
        # Per-consumer accesses, so "0 hits" is attributable to a caller.
        self._by_consumer = {}

    def _path(self, key):
        return self.directory / f"{key}.json"

    def _note(self, consumer, *, hit):
        record = self._by_consumer.setdefault(
            consumer, {"hits": 0, "misses": 0, "keys": set()})
        record["hits" if hit else "misses"] += 1
        return consumer

    def get(self, key, *, consumer="unlabelled"):
        """The stored payload, or None. A corrupt entry is a miss, not a crash."""
        self._keys.add(key)
        self._by_consumer.setdefault(
            consumer, {"hits": 0, "misses": 0, "keys": set()})["keys"].add(key)
        if not self.enabled:
            self.misses += 1
            self._note(consumer, hit=False)
            return None
        path = self._path(key)
        if not path.is_file():
            self.misses += 1
            self._note(consumer, hit=False)
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.misses += 1
            self._note(consumer, hit=False)
            return None
        if not isinstance(payload, dict):
            # A JSON array or scalar is not an entry this cache wrote. The
            # Checker's fourth finding: `payload.get` raised AttributeError on
            # `[]`, turning a corrupt file into a crash instead of a miss.
            self.misses += 1
            self._note(consumer, hit=False)
            return None
        if payload.get("key") != key:
            # A file whose name does not match its own key is not this entry.
            self.misses += 1
            self._note(consumer, hit=False)
            return None
        self.hits += 1
        self._note(consumer, hit=True)
        return payload

    def put(self, key, payload, *, consumer="unlabelled"):
        """Store a payload. Never raises on a write failure: a cache is optional."""
        if not self.enabled:
            return None
        if not isinstance(payload, dict):
            raise RunCacheError("a cache payload must be a mapping")
        record = dict(payload)
        record["key"] = key
        record["search_size"] = SEARCH_SIZE
        record["consumer"] = consumer
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            temporary = self._path(key).with_suffix(".tmp")
            temporary.write_text(
                json.dumps(record, sort_keys=True, separators=(",", ":")),
                encoding="utf-8")
            os.replace(temporary, self._path(key))
        except OSError:
            return None
        return record

    def consumer_stats(self):
        """`{consumer: {hits, misses, accesses}}`, for the per-consumer report."""
        return {name: {"hits": record["hits"], "misses": record["misses"],
                       "accesses": len(record["keys"])}
                for name, record in sorted(self._by_consumer.items())}

    def search_size(self):
        """The number of distinct cells this invocation actually asked about.

        This is **not** the number a deflation uses, and the Checker's round-3
        check 6 is why the two must be named apart. A five-cell view of an
        existing 27-cell search asks this cache about five keys, while the
        campaign that produced those results searched 27 cells — the ledger
        keeps the 27, correctly. An earlier warning here told the reader that "a
        deflation must use the number actually run", which was wrong in exactly
        that case: it would have shrunken the search history to a subset view.

        The deflation count comes from the ledger's identity set. Use
        `campaign_search_size` for anything statistical.
        """
        return len(self._keys)

    def campaign_search_size(self, *, declared=True):
        """The number a deflation may use: the declared grid, never this counter.

        `declared=True` returns `SEARCH_SIZE`, which is the pre-registered cell
        count for B1. A caller with access to the ledger should prefer
        `Ledger.trial_count(rule=...)`, which is the real campaign history and
        the only number that survives renaming a dataset or viewing a subset.
        """
        return SEARCH_SIZE if declared else self.search_size()

    def stats(self):
        return {"hits": self.hits, "misses": self.misses,
                "search_size": self.search_size(),
                "declared_search_size": SEARCH_SIZE}
