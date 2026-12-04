"""The session runner: the one operational entry point.

Source: audit findings F3 and F5 — "there is no runner that performs the R1
session loop" and "the five rule families lack an operational caller".

This module owns the lifecycle that nothing else owned:

    load frozen spec -> verify pin -> open session -> for each cycle:
        classify the window -> fetch bars -> run the rule family
        -> route every candidate through finalise() -> record the decision
        -> deliver an alert -> (owner confirms) -> submit
    -> close session -> record faults -> report

Two invariants it must never break, both enforced by construction rather than
by discipline:

1. **`finalise()` is the only path to a TICKET.** The runner calls the strategy
   `scan()`, which already routes through `finalise()`. The runner never
   constructs a `ScanResult` itself.
2. **The runner never submits an order.** It produces a ticket and an alert.
   Submission stays behind the workflow's literal `CONFIRM` gate, which the
   owner supplies. A runner that could submit would make the objective's
   "owner confirms every trade" false.

Pure orchestration: the clock, the bar source and the sinks are injected, so
the whole lifecycle is testable without a network or a real clock.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

from . import faults as fault_mod
from .alert import ConsoleSink, deliver, make_alert
from .scan import Decision, DecisionRecord, ReasonCode, ScanStore
from .session import Session, SessionStore, make_session_id
from .costs import check_stop_viability, round_trip_cost
from .spec import SpecError, check_viability_floor, verify_pin
from .windows import LONDON_OPEN, US_EQUITY_OPEN, WindowKind, classify



@dataclass(frozen=True)
class _CheckedResult:
    """A rule result after the T-I1 contract guard: plain, already-read fields."""

    decision: Decision
    reason_code: ReasonCode
    detail: str
    setup: object = None
    entry: Decimal | None = None   # read once by the guard (TICKET only)
    stop: Decimal | None = None

class RunnerError(ValueError):
    pass


def _outcome_for(decision, reason_code):
    """Map a decision to the outcome category it represents.

    A TICKET is not an outcome — it is an offer awaiting the owner — so it maps
    to `owner_declined` only once declined. Until then it is recorded as a
    ticket and the session still counts as covered.
    """
    if decision is Decision.TICKET:
        return fault_mod.OutcomeCategory.TICKET_EXPIRED
    if reason_code is ReasonCode.OUTSIDE_WINDOW:
        return fault_mod.OutcomeCategory.OUTSIDE_SESSION
    if reason_code is ReasonCode.COST_TOO_HIGH:
        return fault_mod.OutcomeCategory.COST_BLOCKED
    if reason_code is ReasonCode.SPREAD_TOO_WIDE:
        return fault_mod.OutcomeCategory.SPREAD_BLOCKED
    return fault_mod.OutcomeCategory.NO_SETUP


@dataclass(frozen=True)
class CycleResult:
    """What one scan cycle produced for one symbol."""

    symbol: str
    decision: Decision
    reason_code: ReasonCode
    detail: str
    setup: object | None = None


@dataclass
class RunnerReport:
    """The outcome of a whole session run."""

    session_id: str
    cycles: int = 0
    decisions: int = 0
    tickets: int = 0
    blocked: int = 0
    no_setup: int = 0
    faults: list = field(default_factory=list)
    outcomes: list = field(default_factory=list)
    qualified: bool = False
    qualification_reason: str = ""

    @property
    def fault_count(self):
        return len(self.faults)


class Runner:
    """Runs one session against one frozen spec.

    Every collaborator is injected. `bars_for` returns the closed bars for a
    symbol; `rule_for` returns the strategy `scan` callable for the spec's
    strategy name; `now` returns the current UTC time.
    """

    def __init__(self, *, spec, pinned_sha256, sessions, scans, alerts,
                 bars_for, rule_for, now, decided_by="runner",
                 alert_sink=None, journal=None, exposure_check=None,
                 size_check=None, session_guard=None):
        self.spec = spec
        self.pinned_sha256 = pinned_sha256
        self.sessions = sessions
        self.scans = scans
        self.alerts = alerts
        self.bars_for = bars_for
        self.rule_for = rule_for
        self.now = now
        self.decided_by = decided_by
        self.alert_sink = alert_sink
        self.journal = journal
        # Optional correlated-exposure gate. When supplied it is called with
        # (symbol, risk_frac) and must return a verdict with `.allowed`.
        self.exposure_check = exposure_check
        # Optional order-size gate. Called with (symbol, setup) and must return
        # a verdict with `.allowed`. Separate from the exposure gate because a
        # position can be inside the risk cap and still be an oversized order.
        self.size_check = size_check
        # Optional session-level halt gate. Called once per cycle with no
        # arguments and must return a state with `.halted`. Covers the caps that
        # are not per-ticket: the daily loss total and the open-position count.
        self.session_guard = session_guard
        self._session_id = None
        self._pending_faults = []
        self._tickets = 0

    # -- lifecycle ---------------------------------------------------------

    def open(self, *, venue="bybit", account_alias="demo", watch_items=()):
        """Verify the spec pin, then open a session.

        The pin is verified *before* the session opens, so a mutated spec
        cannot produce a session that looks valid.
        """
        verify_pin(self.spec, self.pinned_sha256)
        rt_cost = round_trip_cost(
            entry_is_maker=self.spec.entry_is_maker,
            exit_is_maker=self.spec.exit_is_maker)
        check_viability_floor(self.spec, rt_cost)
        supported_windows = {"london_open", "us_equity_open"}
        unknown_windows = set(self.spec.windows) - supported_windows
        if unknown_windows:
            raise SpecError(f"unsupported spec windows: {sorted(unknown_windows)}")
        watch_items = tuple(watch_items)
        if any(item.symbol != self.spec.symbol for item in watch_items):
            raise RunnerError("watch items must match the pinned spec symbol")
        started = self.now()
        session_id = make_session_id(started, venue, account_alias)
        session = Session(session_id, started, venue, account_alias,
                          watch_items=watch_items)
        self.sessions.open_session(session)
        self._session_id = session_id
        return session_id

    def run_cycle(self, symbols=None):
        """One scan pass over the watch list. Returns the cycle's results."""
        if self._session_id is None:
            raise RunnerError("open() must be called before run_cycle()")
        symbols = list(symbols) if symbols is not None else [
            item["symbol"] for item in self.sessions.watch_items(self._session_id)
        ]
        if not symbols:
            raise RunnerError("no symbols to scan: the watch list is empty")

        moment = self.now()
        # A session-level halt outranks every per-symbol decision. Checking it
        # here rather than inside `_scan_one` means a halted session records one
        # blocked decision per symbol instead of scanning and then discarding.
        halt = self._halt_reason()
        if halt is not None:
            return [self._record(symbol, moment, Decision.BLOCKED,
                                 ReasonCode.RISK_LIMIT, halt)
                    for symbol in symbols]

        verdict = classify(moment)
        results = []
        for symbol in symbols:
            results.append(self._scan_one(symbol, moment, verdict))
        return results

    def _halt_reason(self):
        """Ask the session guard whether trading may continue.

        A guard that raises is a fault, not a pass: an unreadable position count
        must not be treated as zero positions.
        """
        if self.session_guard is None:
            return None
        try:
            state = self.session_guard()
        except Exception as exc:
            self._fault(fault_mod.FaultCategory.RISK_CHECK_ERROR,
                        f"session guard failed: {exc}")
            return "session guard failed; trading halted"
        if getattr(state, "halted", False):
            reason = getattr(state, "halt_reason", None)
            label = getattr(reason, "value", reason)
            detail = getattr(state, "halt_detail", "") or "session halted"
            return f"SESSION_HALTED ({label}): {detail}"
        return None

    def _scan_one(self, symbol, moment, verdict):
        """Scan one symbol and record the decision. Never raises for a setup."""
        if verdict.kind is WindowKind.STAND_DOWN or not verdict.allowed:
            return self._record(symbol, moment, Decision.BLOCKED,
                                ReasonCode.OUTSIDE_WINDOW, verdict.reason)
        named_windows = {
            "london_open": LONDON_OPEN,
            "us_equity_open": US_EQUITY_OPEN,
        }
        if not any(name in named_windows and
                   named_windows[name][0] <= moment.astimezone(timezone.utc).time()
                   < named_windows[name][1] for name in self.spec.windows):
            return self._record(
                symbol, moment, Decision.BLOCKED, ReasonCode.OUTSIDE_WINDOW,
                "outside the pinned spec's allowed windows")

        try:
            bars = self.bars_for(symbol)
        except Exception as exc:
            self._fault(fault_mod.FaultCategory.DATA_UNAVAILABLE,
                        f"{symbol}: {exc}")
            return self._record(symbol, moment, Decision.BLOCKED,
                                ReasonCode.DATA_STALE, f"bars unavailable: {exc}")

        if not bars:
            self._fault(fault_mod.FaultCategory.DATA_UNAVAILABLE,
                        f"{symbol}: no closed bars")
            return self._record(symbol, moment, Decision.BLOCKED,
                                ReasonCode.DATA_STALE, "no closed bars")

        try:
            rule = self.rule_for(self.spec.strategy)
        except Exception as exc:
            self._fault(fault_mod.FaultCategory.SPEC_MISMATCH,
                        f"unknown strategy {self.spec.strategy!r}: {exc}")
            return self._record(symbol, moment, Decision.BLOCKED,
                                ReasonCode.NO_SETUP,
                                f"unknown strategy {self.spec.strategy!r}")

        try:
            result = rule(bars, **self.spec.params)
        except Exception as exc:
            self._fault(fault_mod.FaultCategory.UNHANDLED_EXCEPTION,
                        f"{symbol}: {type(exc).__name__}: {exc}")
            return self._record(symbol, moment, Decision.BLOCKED,
                                ReasonCode.NO_SETUP,
                                f"strategy raised: {type(exc).__name__}")

        # Contract guard (T-I1). Read every field the runner uses exactly once,
        # inside a try, and continue only with that snapshot: a rule's result
        # whose attributes are missing, mistyped or raise is a spec/code
        # mismatch, recorded as BLOCKED rather than crashing the cycle. A
        # TICKET's setup must also carry a Buy/Sell side and Decimal entry and
        # stop, which is what the cost and exposure checks below read.
        problem = None
        entry = stop = None
        try:
            decision = result.decision
            reason_code = result.reason_code
            detail = result.detail
            setup = result.setup
            if not isinstance(decision, Decision):
                problem = "decision is not a Decision"
            elif not isinstance(reason_code, ReasonCode):
                problem = "reason_code is not a ReasonCode"
            elif not isinstance(detail, str):
                problem = "detail is not a str"
            elif decision is Decision.TICKET and setup is not None:
                # Read once; the checks below use only these copies.
                side = getattr(setup, "side", None)
                entry = getattr(setup, "entry", None)
                stop = getattr(setup, "stop", None)
                if not (side in ("Buy", "Sell")
                        and isinstance(entry, Decimal) and entry.is_finite()
                        and isinstance(stop, Decimal) and stop.is_finite()
                        and entry > 0 and stop > 0 and entry != stop):
                    problem = ("TICKET setup needs side Buy/Sell and finite, "
                               "positive, distinct Decimal entry and stop")
        except Exception as exc:
            problem = f"reading the result raised {type(exc).__name__}"
        if problem is not None:
            self._fault(fault_mod.FaultCategory.SPEC_MISMATCH,
                        f"{symbol}: rule returned {type(result).__name__}: "
                        f"{problem}")
            return self._record(symbol, moment, Decision.BLOCKED,
                                ReasonCode.NO_SETUP,
                                f"malformed rule result: {problem}")
        result = _CheckedResult(decision, reason_code, detail, setup,
                                entry, stop)

        if result.decision is Decision.TICKET:
            setup = result.setup
            if setup is None:
                self._fault(fault_mod.FaultCategory.SPEC_MISMATCH,
                            f"{symbol}: TICKET result has no setup")
                return self._record(symbol, moment, Decision.BLOCKED,
                                    ReasonCode.RISK_LIMIT,
                                    "ticket result did not include a setup")
            rt_cost = round_trip_cost(
                entry_is_maker=self.spec.entry_is_maker,
                exit_is_maker=self.spec.exit_is_maker)
            # Only the guard's copies of entry and stop are used here.
            try:
                viability = check_stop_viability(
                    result.entry, result.stop, rt_cost,
                    max_cost_r=self.spec.max_cost_r)
                stop_frac = abs(result.entry - result.stop) / result.entry
            except Exception as exc:
                self._fault(fault_mod.FaultCategory.SPEC_MISMATCH,
                            f"{symbol}: TICKET setup failed the cost check: "
                            f"{type(exc).__name__}: {exc}")
                return self._record(symbol, moment, Decision.BLOCKED,
                                    ReasonCode.NO_SETUP,
                                    "malformed rule result: cost check raised")
            if not viability.allowed or stop_frac < self.spec.min_stop_frac:
                detail = (viability.reason if not viability.allowed else
                          f"stop {stop_frac * 100:.3f}% is below pinned spec floor "
                          f"{self.spec.min_stop_frac * 100:.3f}%")
                return self._record(symbol, moment, Decision.BLOCKED,
                                    ReasonCode.COST_TOO_HIGH, detail)
            blocked = self._exposure_blocks(symbol, result.setup)
            if blocked is not None:
                return self._record(symbol, moment, Decision.BLOCKED,
                                    ReasonCode.RISK_LIMIT, blocked)
            blocked = self._size_blocks(symbol, result.setup)
            if blocked is not None:
                return self._record(symbol, moment, Decision.BLOCKED,
                                    ReasonCode.RISK_LIMIT, blocked)

        return self._record(symbol, moment, result.decision,
                            result.reason_code, result.detail, result.setup)

    def _exposure_blocks(self, symbol, setup):
        """Check the correlated-exposure cap before offering a ticket.

        A ticket that would stack a third correlated position is not a setup
        problem, it is a portfolio problem, so it is blocked rather than
        silently offered.
        """
        if setup is None:
            self._fault(fault_mod.FaultCategory.RISK_CHECK_ERROR,
                        f"{symbol}: TICKET did not include an exposure-sized setup")
            return "exposure sizing unavailable"
        if self.exposure_check is None:
            self._fault(fault_mod.FaultCategory.RISK_CHECK_ERROR,
                        f"{symbol}: exposure check is not configured")
            return "exposure check unavailable; ticket blocked"
        try:
            # The callback owns sizing and account equity. Stop/entry fraction
            # is not portfolio exposure and must never be used as a substitute.
            verdict = self.exposure_check(symbol, setup)
        except Exception as exc:
            self._fault(fault_mod.FaultCategory.RISK_CHECK_ERROR,
                        f"{symbol}: exposure check failed: {exc}")
            return "exposure check failed"
        if not getattr(verdict, "allowed", False):
            return getattr(verdict, "reason", "exposure cap reached")
        return None

    def _size_blocks(self, symbol, setup):
        """Check the declared order-size caps before offering a ticket.

        The exposure gate answers "is this too much risk"; this answers "is
        this too large an order". They fail differently: a position can be
        inside the risk cap and still be an order the account was never meant
        to place, because the two are computed from different inputs.
        """
        if self.size_check is None:
            return None
        try:
            verdict = self.size_check(symbol, setup)
        except Exception as exc:
            self._fault(fault_mod.FaultCategory.RISK_CHECK_ERROR,
                        f"{symbol}: size check failed: {exc}")
            return "size check failed"
        if not getattr(verdict, "allowed", False):
            return getattr(verdict, "reason", "order size cap reached")
        return None

    def _record(self, symbol, moment, decision, reason_code, detail, setup=None):
        record = DecisionRecord(
            session_id=self._session_id, symbol=symbol,
            category=self.spec.category, card=self.spec.spec_id,
            decided_utc=moment, decision=decision, reason_code=reason_code,
            decided_by=self.decided_by, detail=detail,
            spec_sha256=self.spec.sha256 if decision is Decision.TICKET else None)
        try:
            self.scans.record(record)
        except Exception as exc:
            self._fault(fault_mod.FaultCategory.JOURNAL_IO_ERROR,
                        f"{symbol}: decision not recorded: {exc}")
        # Count the ticket here rather than deriving it at close time. The
        # report is what the operator reads, and a ticket count that is always
        # zero makes a working session look like a dead one.
        if decision is Decision.TICKET:
            self._tickets += 1
        # Every non-fault conclusion is an outcome event. Without this the
        # session has no events at all and cannot qualify, which would make R1
        # unreachable even for a perfectly clean run.
        self._pending_faults.append(
            fault_mod.SessionEvent(_outcome_for(decision, reason_code), detail))
        if decision is Decision.TICKET and setup is not None:
            self._alert(symbol, moment, setup)
        return CycleResult(symbol, decision, reason_code, detail, setup)

    def _alert(self, symbol, moment, setup):
        """Deliver an alert. A delivery failure is a fault, not a silent drop."""
        try:
            alert = make_alert(
                session_id=self._session_id, symbol=symbol,
                category=self.spec.category, card=self.spec.spec_id,
                side=setup.side, entry=setup.entry, stop=setup.stop,
                target=setup.target, alerted_utc=moment,
                reason=f"spec {self.spec.spec_id} {self.spec.sha256[:12]}")
            sink = self.alert_sink or ConsoleSink()
            if not deliver(alert, [sink], log=self.alerts):
                self._fault(fault_mod.FaultCategory.TRANSPORT_ERROR,
                            f"{symbol}: alert sink did not confirm delivery")
        except Exception as exc:
            self._fault(fault_mod.FaultCategory.TRANSPORT_ERROR,
                        f"{symbol}: alert not delivered: {exc}")

    def _fault(self, category, detail):
        self._pending_faults.append(fault_mod.SessionEvent(category, detail))

    # -- closing -----------------------------------------------------------

    def close(self):
        """Close the session, record faults, and decide R1 qualification."""
        if self._session_id is None:
            raise RunnerError("open() must be called before close()")
        ended = self.now()
        events = list(self._pending_faults)
        fault_count = fault_mod.count_faults(events)
        self.sessions.close_session(self._session_id, ended,
                                    fault_count=fault_count)
        decisions = len(self.scans.decisions(self._session_id))
        qualified, reason = fault_mod.qualifies_for_streak(events, decisions)
        summary = fault_mod.summarise(events)
        report = RunnerReport(
            session_id=self._session_id,
            decisions=decisions,
            tickets=self._tickets,
            faults=[e for e in events if e.is_fault],
            outcomes=[e for e in events if e.is_outcome],
            qualified=qualified, qualification_reason=reason)
        self._session_id = None
        self._tickets = 0
        return report
