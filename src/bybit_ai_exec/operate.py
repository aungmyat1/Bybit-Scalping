"""The operational entry point: wire the runner to real collaborators.

Source: the "ready to trade, not backtest" sign-off criteria. `runner.py` owns
the lifecycle but takes every collaborator by injection, which is right for
testing and useless for operating. This module is the one place that decides
*which* concrete bar source, rule, exposure check and alert sink a real session
gets, so the wiring is reviewable in one file instead of scattered across
scripts.

The boundary this module must not cross:

- It builds a `Runner` and calls `open` / `run_cycle` / `close`. It never
  constructs a `ScanResult` and never submits an order.
- A missing or broken collaborator is a **fault**, not a silent default. If the
  exposure check cannot be built, the session must not start, because a runner
  with no exposure gate would offer tickets that stack correlated risk.

Everything here is deterministic given its inputs. The clock, the bar source
and the sinks are parameters, so the same wiring is exercised by tests.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import faults as fault_mod
from .account import (
    AccountError,
    AccountLimits,
    check_order_size,
    check_symbol,
    daily_loss_limit_r,
    verify_account,
)
from .alert import AlertLog, ConsoleSink
from .bars import BarSourceError, CsvBarSource, verify_manifest
from .exposure import Exposure, ExposureError, check as exposure_check
from .guard import GuardError, GuardState, HaltReason, TradeOutcome, evaluate as guard_evaluate
from .runner import Runner, RunnerError
from .scan import ScanStore
from .session import SessionStore, WatchItem
from .spec import SpecError, load_pinned
from .strategy import rule_adapters
from .strategy.ema_pullback import scan as ema_scan
from .strategy.failed_daily_level import scan as daily_scan
from .strategy.hourly_box_sweep import scan as box_scan
from .strategy.opening_range_fade import atr as orf_atr
from .strategy.opening_range_fade import scan as orf_scan
from .strategy.reversal_zone import scan as zone_scan
from .strategy.sweep_continuation import scan as cont_scan
from .strategy.trend_following import scan as trend_scan
from .strategy.opening_range_fade import ScanResult as _ScanResult
from .strategy.opening_range_fade import finalise as _finalise
from .scan import Decision as _Decision, ReasonCode as _ReasonCode
from .strategy.vwap_bounce import scan as vwap_scan


class OperateError(RuntimeError):
    """A wiring problem that must stop the session before it starts."""


@dataclass(frozen=True)
class B1TicketSetup:
    """A B1 setup in the shape the runner and `finalise()` read.

    B1 has no fixed target: its exit is the trailing 20-bar Donchian channel
    (see `trend_following.TrendSetup`). `rr` is therefore reported as 0 and
    never used to accept the ticket; `finalise()` is called without `win_prob`,
    so only the spread and stop-viability gates apply. `target` is deliberately
    absent: a consumer that needs a fixed target (alerts, management) must not
    receive an invented one.
    """

    side: str
    entry: Decimal
    stop: Decimal
    exit_level: Decimal
    breakout_level: Decimal
    ema: Decimal
    filtered: bool

    @property
    def stop_distance(self):
        return abs(self.entry - self.stop)

    @property
    def rr(self):
        return Decimal("0")


def b1_scan(bars, **params):
    """Adapter: `trend_following.scan` -> the runner's `ScanResult` (T-I1).

    `(setup, "ok")` becomes a TICKET through `finalise()`; `(None, reason)`
    becomes NO_SETUP with the reason text kept. B1's signal rules are not
    changed: the adapter only translates the return type.
    """
    result = trend_scan(bars, **params)
    if not (isinstance(result, tuple) and len(result) == 2):
        raise OperateError(
            f"trend_following.scan returned {type(result).__name__}, "
            "expected (setup, reason)")
    setup, reason = result
    if setup is None:
        return _ScanResult(_Decision.NO_SETUP, _ReasonCode.NO_SETUP, str(reason))
    wrapped = B1TicketSetup(
        side=setup.side, entry=setup.entry, stop=setup.stop,
        exit_level=setup.exit_level, breakout_level=setup.breakout_level,
        ema=setup.ema, filtered=setup.filtered)
    verdict = _finalise(wrapped)
    if verdict.decision is not _Decision.TICKET:
        return verdict
    return dataclasses.replace(
        verdict,
        detail=(f"{wrapped.side} breakout of {wrapped.breakout_level}; "
                f"trailing exit {wrapped.exit_level}; no fixed target"))


# The rule families the runner can dispatch to. A spec naming anything else is
# a spec mismatch, not a fallback.
#
# These are the *strategy* scan functions, which return a `ScanResult` carrying
# a Decision and a ReasonCode. The harness adapters in `strategy.rule_adapters`
# return `Setup | None` instead, because the harness owns scoring. The runner
# needs the richer contract: it records the reason a candidate was rejected.
RULES = {
    "opening_range_fade": orf_scan,
    "ema_pullback": ema_scan,
    "hourly_box_sweep": box_scan,
    "failed_daily_level": daily_scan,
    "vwap_bounce": vwap_scan,
    "sweep_continuation": cont_scan,
    "reversal_zone": zone_scan,
    "trend_following": b1_scan,  # adapter, not the raw (setup, reason) scan
}

# Spec parameter name -> strategy keyword name, per strategy. The spec is the
# frozen artifact, so its vocabulary is the one that must not drift.
PARAM_ALIASES = {
    "opening_range_fade": {
        "min_range_to_atr": "min_ratio",
        "max_range_to_atr": "max_ratio",
    },
}


def rule_for(name):
    """Resolve a spec's strategy name to its scan callable.

    Raises rather than returning None: an unknown strategy means the spec and
    the code disagree, and continuing would record decisions from a rule that
    does not exist.
    """
    try:
        return RULES[name]
    except KeyError:
        raise OperateError(
            f"unknown strategy {name!r}; known: {sorted(RULES)}") from None


def _no_setup(detail):
    """A NO_SETUP result for a candidate that was real but is no longer live."""
    from .scan import Decision, ReasonCode, ScanResult
    return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP, detail)


def make_rule(spec):
    """Bind a spec's strategy and parameters into a `bars -> ScanResult` callable.

    The opening-range family needs a session anchor and 24/7 crypto has none,
    so the anchor is derived from the spec's declared windows. Every other
    family reads only the tail of the history and ignores it.

    The ATR is computed over the full history and passed in, so the rule sees
    the same ATR a live runner would rather than a session-only one.

    Spec parameter names are translated to the strategy's internal names here.
    The spec is the frozen, hash-pinned artifact, so its vocabulary is the one
    that must not change; the strategy's keyword names are implementation
    detail. An untranslated name raises rather than being dropped, because a
    silently ignored parameter means the pinned spec is not what ran.
    """
    scan = rule_for(spec.strategy)
    params = spec.params
    windows = spec.windows
    aliases = PARAM_ALIASES.get(spec.strategy, {})

    def _rule(bars, **_extra):
        # The runner already spreads `spec.params` into the call, so the
        # parameters are bound here and `_extra` is accepted rather than
        # rejected.
        raw = dict(params)
        raw.update(_extra)
        kwargs = {}
        for key, value in raw.items():
            # The spec stores every number as a string so the canonical hash is
            # stable across JSON serialisers. The strategies compare against
            # Decimal, so the coercion belongs here rather than in each rule.
            if isinstance(value, str):
                try:
                    value = Decimal(value)
                except InvalidOperation:
                    pass
            kwargs[aliases.get(key, key)] = value
        if spec.strategy == "opening_range_fade":
            start = rule_adapters.session_start_for(bars, windows)
            session = bars[start:]
            kwargs["atr_value"] = orf_atr(bars)
            # A live runner must only act on the bar that just closed. The
            # session grows one bar at a time, so a sweep found earlier stays
            # "in the window" and would re-offer the same ticket every cycle.
            kwargs["trigger_only"] = True
            return scan(session, **kwargs)
        kwargs["atr_value"] = orf_atr(bars)
        return scan(bars, **kwargs)

    return _rule


@dataclass(frozen=True)
class AccountState:
    """What the exposure gate needs to know about the account.

    `equity` is the account equity in quote currency and `open_risk_frac` is
    the sum of the risk already committed by open positions, as a fraction of
    equity. Both are supplied by the caller because this module does not talk
    to the exchange.
    """

    equity: Decimal
    open_positions: tuple = ()

    def __post_init__(self):
        try:
            equity = Decimal(str(self.equity))
        except Exception:
            raise OperateError("equity: invalid numeric value") from None
        if not equity.is_finite() or equity <= 0:
            raise OperateError("equity must be positive and finite")
        object.__setattr__(self, "equity", equity)
        object.__setattr__(self, "open_positions", tuple(self.open_positions))


def make_exposure_check(account, *, risk_frac, groups=None,
                        group_cap=Decimal("0.02"),
                        total_cap=Decimal("0.03")):
    """Build the callback `Runner` expects, closing over the account state.

    The runner calls this with `(symbol, setup)` and needs a verdict with
    `.allowed`. Sizing is done here, not in the runner, because the runner has
    no account equity and must never guess one.

    `risk_frac` is the fraction of equity risked per trade. It is a parameter
    rather than a constant so the caller states it explicitly.
    """
    if not isinstance(account, AccountState):
        raise OperateError("account must be an AccountState")
    try:
        risk = Decimal(str(risk_frac))
    except Exception:
        raise OperateError("risk_frac: invalid numeric value") from None
    if not risk.is_finite() or risk <= 0:
        raise OperateError("risk_frac must be positive and finite")

    def _check(symbol, setup):
        proposed = Exposure(symbol=symbol, risk_frac=risk, side=setup.side)
        return exposure_check(proposed, account.open_positions, groups=groups,
                              group_cap=group_cap, total_cap=total_cap)

    return _check


def make_size_check(limits, *, equity, risk_frac):
    """Build the order-size callback the runner expects.

    The quantity is derived from the risk budget and the stop distance, which
    is the only sizing that respects both the risk model and the declared caps.
    A caller that passed a quantity directly would be able to bypass the risk
    model, so the quantity is computed here and nowhere else.
    """
    if not isinstance(limits, AccountLimits):
        raise OperateError("limits must be an AccountLimits")
    try:
        eq = Decimal(str(equity))
        risk = Decimal(str(risk_frac))
    except Exception:
        raise OperateError("equity and risk_frac must be numeric") from None
    if eq <= 0 or risk <= 0:
        raise OperateError("equity and risk_frac must be positive")

    def _check(symbol, setup):
        stop_distance = abs(setup.entry - setup.stop)
        if stop_distance <= 0:
            raise OperateError("setup has no stop distance")
        risk_usdt = eq * risk
        qty = risk_usdt / stop_distance
        return check_order_size(limits, price=setup.entry, qty=qty)

    return _check


def make_guard_check(trades, **kwargs):
    """Build a callable that reports whether trading may continue.

    The runner does not call this itself — the guard is a session-level gate,
    not a per-cycle one — so the operator calls it between cycles.
    """
    def _check():
        return guard_evaluate(trades, **kwargs)
    return _check


def make_position_reader(client, *, category="linear", settle_coin="USDT",
                         attempts=3, sleep=None):
    """Build a callable that reads the open-position count from the exchange.

    The count must be re-read each cycle, not captured at session start: a
    position can open or close outside the runner, and a stale count makes the
    cap check meaningless in exactly the case it exists to catch.

    A read failure raises rather than returning 0. Returning 0 would be the
    worst possible default - it reports "no positions" when the truth is
    unknown, and the cap would then permit a position that may already exist.
    The runner maps the raise to a `risk_check_error` fault and halts.

    The read is retried before raising. A single dropped packet is not evidence
    that the account state is unknown, and halting a session on one blip makes
    the guard fire on network weather rather than on risk. The retry is bounded
    so a genuinely unreachable exchange still fails closed.
    """
    if client is None:
        raise OperateError("a transport is required to read positions")
    pause = sleep if sleep is not None else (lambda _s: None)

    def _count():
        last = None
        for attempt in range(max(1, attempts)):
            try:
                result = client.call(
                    "GET", "/v5/position/list",
                    {"category": category, "settleCoin": settle_coin},
                    private=True)
                rows = result.get("result", {}).get("list", [])
                return len([r for r in rows
                            if Decimal(str(r.get("size") or "0")) > 0])
            except Exception as exc:
                last = exc
                if attempt + 1 < attempts:
                    pause(0.5 * (attempt + 1))
        raise last

    return _count


def make_session_guard(limits, *, equity, risk_frac, trades=(), open_count=0,
                       now=None, full_limits=None):
    """Build the per-cycle halt check the runner calls before each scan.

    Every session-level cap is enforced here, and each one is read from the
    `Limits` object rather than from a module constant. That matters: four of
    these fields previously had no enforcing call site at all, so the README
    documented a 3-loss halt and a 10-trade cap that nothing checked. A limit
    that is documented but never checked is worse than a duplicate, because it
    reads as protection.

    The caps, and why each lives here rather than in a per-ticket gate:

    - `max_daily_loss_usdt` / `max_daily_loss_pct` - a running total across
      closed trades, converted to R because R is the unit the risk model uses.
    - `max_open_positions` - a count of what the account already holds.
    - `max_consecutive_losses` - a streak across closed trades, with a
      `loss_halt_hours` cooldown after it trips.
    - `max_consecutive_violations` - a streak of rule violations.
    - `max_trades` - a count of closed trades.

    `open_count` is a callable so the count can be re-read each cycle; a fixed
    integer would freeze the position count at session start. `now` is a
    callable for the same reason: the loss cooldown is a wall-clock comparison
    and a frozen clock would make it permanent.

    `full_limits` is the `limits.Limits` object. It is needed because
    `AccountLimits` is only the subset the account guards act on and does not
    carry the streak or trade caps. When it is absent the guard falls back to
    the module defaults, which is what the account-only tests exercise; the
    operational path always passes it.
    """
    if not isinstance(limits, AccountLimits):
        raise OperateError("limits must be an AccountLimits")
    if full_limits is not None:
        from .limits import Limits
        if not isinstance(full_limits, Limits):
            raise OperateError("full_limits must be a limits.Limits")
    try:
        eq = Decimal(str(equity))
    except Exception:
        raise OperateError("equity must be numeric") from None
    if eq <= 0:
        raise OperateError("equity must be positive")
    # The daily cap is the lower of the USDT cap and the percentage cap, and
    # only `limits.Limits` carries both. Computing it from `AccountLimits`
    # alone silently dropped the percentage, which is the half that binds on a
    # small account.
    if full_limits is not None:
        loss_cap_r = full_limits.daily_loss_limit_r(eq)
    else:
        loss_cap_r = daily_loss_limit_r(limits, equity=eq, risk_frac=risk_frac)
    count_of = open_count if callable(open_count) else (lambda: open_count)
    clock = now if callable(now) else (lambda: now)

    def _check():
        try:
            current = int(count_of())
        except Exception as exc:
            raise OperateError(f"cannot read the open-position count: {exc}") from None
        # The position cap is checked here rather than through `max_trades`,
        # which counts closed trades and would conflate two different limits.
        if current >= limits.max_open_positions:
            return GuardState(
                trades=tuple(trades), halted=True,
                halt_reason=HaltReason.MAX_POSITIONS,
                halt_detail=(f"{current} open positions, cap is "
                             f"{limits.max_open_positions}"))
        if full_limits is None:
            return guard_evaluate(trades, max_daily_loss_r=loss_cap_r)
        return guard_evaluate(
            trades,
            max_daily_loss_r=loss_cap_r,
            max_consecutive_violations=full_limits.max_consecutive_violations,
            max_trades=full_limits.max_trades,
            max_consecutive_losses=full_limits.max_consecutive_losses,
            loss_halt_hours=full_limits.loss_halt_hours,
            now=clock())

    return _check


def build_runner(*, spec_path, pinned_sha256, bars_path, db_path,
                 account, risk_frac, now=None, interval_minutes=15,
                 manifest_path=None, groups=None, alert_sink=None, decided_by="runner",
                 watch_window=None, limits=None, actual_uid=None,
                 position_reader=None, full_limits=None):
    """Wire a `Runner` to a CSV bar source and the SQLite stores.

    Every collaborator is constructed here so a missing one fails at build
    time, before a session is opened. That ordering matters: a session that
    opens and then discovers it has no exposure gate has already recorded
    decisions it should not have made.

    When `limits` is supplied the account identity and symbol allowlist are
    enforced before the session opens. Passing `limits` without `actual_uid`
    is a configuration error, not a skipped check: a pin that is never compared
    is not a pin.
    """
    now = now or (lambda: datetime.now(timezone.utc))

    if limits is not None:
        if not isinstance(limits, AccountLimits):
            raise OperateError("limits must be an AccountLimits")
        if actual_uid is None:
            raise OperateError(
                "limits were supplied without the exchange UID; a pin that is "
                "never compared is not a pin")
        try:
            verify_account(limits, actual_uid=actual_uid)
        except AccountError as exc:
            raise OperateError(str(exc)) from None

    try:
        spec, committed_pin = load_pinned(spec_path)
    except SpecError as exc:
        raise OperateError(f"spec could not be loaded and pinned: {exc}") from None
    if pinned_sha256 != committed_pin:
        raise OperateError("supplied spec pin does not match the committed pin")

    if limits is not None:
        try:
            check_symbol(limits, spec.symbol)
        except AccountError as exc:
            raise OperateError(str(exc)) from None

    if spec.strategy not in RULES:
        raise OperateError(
            f"spec names strategy {spec.strategy!r}, which is not implemented")

    timeframe = spec.timeframe.upper()
    if timeframe.startswith("M"):
        expected_minutes = int(timeframe[1:])
    elif timeframe.startswith("H"):
        expected_minutes = int(timeframe[1:]) * 60
    else:
        raise OperateError(f"unsupported spec timeframe: {spec.timeframe}")
    if interval_minutes != expected_minutes:
        raise OperateError(
            f"bar interval {interval_minutes}m does not match pinned spec "
            f"timeframe {spec.timeframe}")

    bars_path = Path(bars_path)
    if manifest_path is None:
        manifest_path = bars_path.with_name(
            bars_path.stem.replace("_bars", "_manifest") + ".json")
    try:
        verify_manifest(bars_path, manifest_path)
    except (BarSourceError, OSError, ValueError) as exc:
        raise OperateError(f"bar artifact verification failed: {exc}") from None

    try:
        source = CsvBarSource(bars_path, interval_minutes=interval_minutes,
                              now=now)
    except BarSourceError as exc:
        raise OperateError(f"bar source could not be built: {exc}") from None

    exposure = make_exposure_check(account, risk_frac=risk_frac, groups=groups)
    size = (make_size_check(limits, equity=account.equity, risk_frac=risk_frac)
            if limits is not None else None)
    guard = (make_session_guard(limits, equity=account.equity,
                                risk_frac=risk_frac,
                                open_count=(position_reader
                                            if position_reader is not None
                                            else len(account.open_positions)),
                                now=now, full_limits=full_limits)
             if limits is not None else None)

    sessions = SessionStore(db_path)
    scans = ScanStore(db_path)
    alerts = AlertLog(db_path)

    def bars_for(symbol):
        return source.bars(symbol)

    runner = Runner(
        spec=spec, pinned_sha256=pinned_sha256, sessions=sessions,
        scans=scans, alerts=alerts, bars_for=bars_for,
        rule_for=lambda _name: make_rule(spec),
        now=now, decided_by=decided_by, alert_sink=alert_sink,
        exposure_check=exposure, size_check=size, session_guard=guard)

    return runner, spec, source


def watch_item_for(spec, *, start_utc, end_utc):
    """The single watch item a pinned spec implies.

    A spec pins one symbol, one category and one timeframe, so the watch list
    is derived from it rather than configured separately. Two sources of truth
    for "what am I trading" is how a session ends up scanning the wrong symbol.
    """
    return WatchItem(
        symbol=spec.symbol, category=spec.category, card=spec.spec_id,
        window_start_utc=start_utc, window_end_utc=end_utc,
        timeframe=spec.timeframe)


def run_session(*, spec_path, pinned_sha256, bars_path, db_path, account,
                risk_frac, cycles=1, now=None, interval_minutes=15,
                groups=None, alert_sink=None, watch_window=None,
                limits=None, actual_uid=None, position_reader=None,
                full_limits=None):
    """Run one complete session: open, scan `cycles` times, close.

    Returns the `RunnerReport`. The report's `qualified` flag is the R1
    verdict for this session: zero faults and at least one recorded decision.
    """
    now = now or (lambda: datetime.now(timezone.utc))
    runner, spec, _source = build_runner(
        spec_path=spec_path, pinned_sha256=pinned_sha256,
        bars_path=bars_path, db_path=db_path, account=account,
        risk_frac=risk_frac, now=now, interval_minutes=interval_minutes,
        groups=groups, alert_sink=alert_sink, limits=limits,
        full_limits=full_limits,
        actual_uid=actual_uid, position_reader=position_reader)

    started = now()
    if watch_window is None:
        from datetime import timedelta
        watch_window = (started, started + timedelta(hours=1))
    item = watch_item_for(spec, start_utc=watch_window[0],
                          end_utc=watch_window[1])

    runner.open(watch_items=(item,))
    try:
        cycle_count = max(1, int(cycles))
        for _ in range(cycle_count):
            runner.run_cycle()
            # A live session waits for the next bar; the harness advances the
            # injected clock instead of sleeping. Without this every cycle
            # would evaluate the same instant and record the same decision.
            advance = getattr(now, "advance", None)
            if callable(advance):
                advance()
    finally:
        # close() must run even if a cycle raised, or the session stays open
        # and the fault-free streak can never advance.
        report = runner.close()
    return report
