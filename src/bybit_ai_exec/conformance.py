"""R2 conformance: recompute every recorded ticket offline and compare.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-6 and defect D7.

The defect: R2 was claimed on the strength of a readiness run that produced
tickets, but nothing recomputed those tickets from the same bars. A ticket that
was never re-derived is a ticket that was never checked — the run proves the
plumbing emitted *something*, not that the rule produced *that*.

This module closes the gap. For every ticket in the journal it:

1. finds the bar the ticket was decided on;
2. re-runs the pinned spec's rule over the bars up to and including that bar;
3. compares direction, entry, stop, and target against the recorded ticket.

The comparison is exact on direction and to the instrument's tick on prices,
because a rule that is re-derived from the same bars must produce the same
numbers. A tolerance would hide the drift the check exists to find.

The verdict is a closed vocabulary: `AGREE`, `DISAGREE`, `NO_BAR` (the bar is
not in the dataset, so the ticket cannot be checked), `NO_RULE` (the spec names
a rule this build does not have). R2 requires 100% `AGREE` over at least 20
tickets; anything else is not conformance.

Pure functions over a journal and a bar series. No network, no clock.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum


class ConformanceError(ValueError):
    """A conformance run that cannot be evaluated."""


class Verdict(str, Enum):
    """Closed vocabulary, so a conformance result can be counted."""

    AGREE = "agree"
    DISAGREE = "disagree"
    NO_BAR = "no_bar"
    NO_RULE = "no_rule"


# R2's gate: 20 tickets at 100% agreement.
MIN_TICKETS = 20
REQUIRED_AGREEMENT = Decimal("1")


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ConformanceError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise ConformanceError(f"{field_name}: must be finite")
    return parsed


@dataclass(frozen=True)
class RecordedTicket:
    """A ticket as the journal recorded it."""

    symbol: str
    side: str
    entry: Decimal
    stop: Decimal
    target: Decimal
    decided_utc: datetime
    spec_sha256: str = ""

    def __post_init__(self):
        if not self.symbol:
            raise ConformanceError("symbol is required")
        if self.side not in ("Buy", "Sell"):
            raise ConformanceError("side must be Buy or Sell")
        for name in ("entry", "stop", "target"):
            object.__setattr__(self, name, _d(getattr(self, name), name))
        if not isinstance(self.decided_utc, datetime):
            raise ConformanceError("decided_utc must be a datetime")
        if self.decided_utc.tzinfo is None:
            raise ConformanceError("decided_utc must be timezone-aware")
        object.__setattr__(self, "decided_utc",
                           self.decided_utc.astimezone(timezone.utc))


@dataclass(frozen=True)
class Comparison:
    """One ticket's conformance result."""

    ticket: RecordedTicket
    verdict: Verdict
    detail: str
    recomputed: object = None

    @property
    def agreed(self):
        return self.verdict is Verdict.AGREE

    def line(self):
        return (f"{self.ticket.decided_utc.isoformat()} "
                f"{self.ticket.symbol} {self.ticket.side}: "
                f"{self.verdict.value} - {self.detail}")


def _bar_at(bars, moment):
    """The bar whose open is exactly `moment`, or None."""
    for bar in bars:
        if bar.open_utc == moment:
            return bar
    return None


def _index_at(bars, moment):
    for index, bar in enumerate(bars):
        if bar.open_utc == moment:
            return index
    return None


def compare_ticket(ticket, bars, rule, *, tick=None):
    """Re-derive one ticket from the bars and compare.

    `rule` is a `bars -> ScanResult` callable, which is what `operate.make_rule`
    produces. `tick` is the instrument's price step; when given, prices are
    compared to it rather than exactly, because a rule that rounds to the tick
    and a journal that stored the rounded value must agree at that precision.
    """
    if not isinstance(ticket, RecordedTicket):
        raise ConformanceError("ticket must be a RecordedTicket")
    bars = list(bars)
    index = _index_at(bars, ticket.decided_utc)
    if index is None:
        return Comparison(
            ticket, Verdict.NO_BAR,
            f"no bar opens at {ticket.decided_utc.isoformat()}; the ticket "
            f"cannot be checked against this dataset")

    try:
        result = rule(bars[:index + 1])
    except Exception as exc:
        return Comparison(ticket, Verdict.NO_RULE,
                          f"the rule raised: {type(exc).__name__}: {exc}")

    setup = getattr(result, "setup", None)
    if setup is None:
        return Comparison(
            ticket, Verdict.DISAGREE,
            f"the rule produced no setup on this bar "
            f"({getattr(result, 'detail', 'no detail')})")

    problems = []
    if setup.side != ticket.side:
        problems.append(f"side {setup.side} != {ticket.side}")
    for name in ("entry", "stop", "target"):
        recorded = getattr(ticket, name)
        derived = _d(getattr(setup, name), name)
        if tick is not None:
            step = _d(tick, "tick")
            if abs(derived - recorded) > step:
                problems.append(f"{name} {derived} != {recorded} "
                                f"(beyond one tick {step})")
        elif derived != recorded:
            problems.append(f"{name} {derived} != {recorded}")

    if problems:
        return Comparison(ticket, Verdict.DISAGREE, "; ".join(problems), setup)
    return Comparison(ticket, Verdict.AGREE,
                      f"{setup.side} {setup.entry}/{setup.stop}/{setup.target}",
                      setup)


@dataclass(frozen=True)
class ConformanceResult:
    """The whole run, and whether it meets R2."""

    comparisons: tuple

    @property
    def total(self):
        return len(self.comparisons)

    @property
    def agreed(self):
        return sum(1 for c in self.comparisons if c.agreed)

    @property
    def agreement(self):
        if not self.comparisons:
            return None
        return Decimal(self.agreed) / Decimal(self.total)

    @property
    def meets_r2(self):
        """20 tickets at 100% agreement, or it is not conformance."""
        return (self.total >= MIN_TICKETS
                and self.agreement is not None
                and self.agreement >= REQUIRED_AGREEMENT)

    def by_verdict(self):
        counts = {}
        for comparison in self.comparisons:
            counts[comparison.verdict.value] = \
                counts.get(comparison.verdict.value, 0) + 1
        return counts

    def disagreements(self):
        return tuple(c for c in self.comparisons if not c.agreed)

    def describe(self):
        if self.total == 0:
            return "no tickets to check"
        share = f"{self.agreement * 100:.1f}%"
        verdict = "meets R2" if self.meets_r2 else "does not meet R2"
        return (f"{self.agreed} of {self.total} tickets agree ({share}); "
                f"{verdict}")


def check(tickets, bars, rule_for, *, tick=None):
    """Run conformance over every ticket.

    `rule_for` maps a ticket to its rule callable, so a journal holding tickets
    from several specs can be checked in one pass. A ticket whose spec cannot be
    resolved is `NO_RULE`, not a silent skip.
    """
    comparisons = []
    for ticket in tickets:
        try:
            rule = rule_for(ticket)
        except Exception as exc:
            comparisons.append(Comparison(
                ticket, Verdict.NO_RULE,
                f"cannot resolve the rule for this ticket: {exc}"))
            continue
        comparisons.append(compare_ticket(ticket, bars, rule, tick=tick))
    return ConformanceResult(tuple(comparisons))


def render(result, *, generated_utc=None):
    """A Markdown report, deterministic for a given result."""
    lines = [
        "# R2 conformance",
        "",
        "Generated by `scripts/conformance.py`. Do not hand-edit.",
        "",
        f"Generated: {generated_utc or 'n/a'}",
        "",
        "Every recorded ticket is re-derived from the same bars by the same",
        "pinned rule. A ticket that was never re-derived was never checked.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Tickets checked | {result.total} |",
        f"| Agreed | {result.agreed} |",
        f"| Agreement | "
        f"{'n/a' if result.agreement is None else f'{result.agreement * 100:.1f}%'} |",
        f"| Required | {MIN_TICKETS} tickets at 100% |",
        f"| Meets R2 | {'yes' if result.meets_r2 else 'no'} |",
        "",
    ]
    counts = result.by_verdict()
    if counts:
        lines += ["## By verdict", "", "| Verdict | Count |", "|---|---|"]
        for verdict, count in sorted(counts.items()):
            lines.append(f"| `{verdict}` | {count} |")
        lines.append("")
    bad = result.disagreements()
    if bad:
        lines += ["## Disagreements", ""]
        for comparison in bad:
            lines.append(f"- {comparison.line()}")
        lines.append("")
    else:
        lines += ["No disagreements.", ""]
    lines += [
        "## What this does not prove",
        "",
        "It proves the rule is implemented faithfully. It does not prove the",
        "rule has an edge: a rule can be reproduced exactly and still lose",
        "money. R2 is a conformance gate, not a viability gate.",
        "",
    ]
    return "\n".join(lines)
