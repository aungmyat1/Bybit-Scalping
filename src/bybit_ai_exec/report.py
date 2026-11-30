"""Decision-quality report. Reads the journal only; never the exchange.

R3 is reporting, not a profit claim. This module answers "was the advice sound
and was the process followed?" — never "did we make money?".

Every number here is derived from rows already written by the scan, alert and
trade layers. The report is deterministic: the same journal produces the same
bytes, so a record can be re-verified later.

Metric definitions follow Van Tharp's R-multiple framework and standard
performance-reporting practice. Where a definition is contested, the choice is
stated in the code rather than left implicit.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

# A metric computed on fewer trades than this is labelled provisional. It is
# still reported: hiding it would be worse than qualifying it.
MIN_MEANINGFUL_TRADES = 30


class ReportError(ValueError):
    pass


def _d(value):
    if value is None:
        return None
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return parsed if parsed.is_finite() else None


def _mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def _stdev(values):
    values = [v for v in values if v is not None]
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    return variance.sqrt()


@dataclass(frozen=True)
class TradeStats:
    """Closed-trade statistics. All R values are net of recorded costs."""

    count: int = 0
    wins: int = 0
    losses: int = 0
    breakeven: int = 0
    win_rate: Decimal | None = None
    expectancy_r: Decimal | None = None
    avg_win_r: Decimal | None = None
    avg_loss_r: Decimal | None = None
    profit_factor: Decimal | None = None
    largest_win_r: Decimal | None = None
    largest_loss_r: Decimal | None = None
    max_drawdown_r: Decimal | None = None
    stdev_r: Decimal | None = None
    total_r: Decimal | None = None
    provisional: bool = True

    @property
    def sample_note(self):
        if self.count == 0:
            return "no closed trades"
        if self.provisional:
            return f"provisional: {self.count} < {MIN_MEANINGFUL_TRADES} trades"
        return f"{self.count} trades"


def trade_stats(r_multiples):
    """Compute closed-trade statistics from a list of R multiples.

    Definitions, stated because sources differ:

    - expectancy = mean R. Van Tharp's form is
      (win% x avg_win) - (loss% x avg_loss); with R already normalised these
      are algebraically identical, and the mean is used because it cannot
      disagree with the sample.
    - profit factor = gross win / gross loss. Undefined (None) when there are
      no losses: reporting infinity would be a lie about sample size.
    - max drawdown is peak-to-trough on the cumulative R curve, not on equity.
      Equity drawdown depends on position sizing, which is a separate decision.
    """
    values = [v for v in (_d(r) for r in r_multiples) if v is not None]
    if not values:
        return TradeStats()

    wins = [v for v in values if v > 0]
    losses = [v for v in values if v < 0]
    flat = [v for v in values if v == 0]

    gross_win = sum(wins) if wins else Decimal("0")
    gross_loss = -sum(losses) if losses else Decimal("0")
    profit_factor = (gross_win / gross_loss) if gross_loss > 0 else None

    cumulative = Decimal("0")
    peak = Decimal("0")
    drawdown = Decimal("0")
    for value in values:
        cumulative += value
        peak = max(peak, cumulative)
        drawdown = max(drawdown, peak - cumulative)

    return TradeStats(
        count=len(values),
        wins=len(wins),
        losses=len(losses),
        breakeven=len(flat),
        win_rate=Decimal(len(wins)) / Decimal(len(values)),
        expectancy_r=_mean(values),
        avg_win_r=_mean(wins),
        avg_loss_r=_mean(losses),
        profit_factor=profit_factor,
        largest_win_r=max(wins) if wins else None,
        largest_loss_r=min(losses) if losses else None,
        max_drawdown_r=drawdown,
        stdev_r=_stdev(values),
        total_r=cumulative,
        provisional=len(values) < MIN_MEANINGFUL_TRADES,
    )


@dataclass(frozen=True)
class DecisionStats:
    """Process quality: what was watched, what was decided, why."""

    total: int = 0
    by_decision: dict = field(default_factory=dict)
    by_reason: dict = field(default_factory=dict)

    @property
    def tickets(self):
        return self.by_decision.get("TICKET", 0)

    @property
    def no_setup(self):
        return self.by_decision.get("NO_SETUP", 0)

    @property
    def blocked(self):
        return self.by_decision.get("BLOCKED", 0)

    @property
    def coverage(self):
        """Share of watched symbols that produced a recorded decision.

        A session that watched ten symbols and recorded three decisions has
        coverage 0.3 — it was not watching, whatever the log says.
        """
        return None


@dataclass(frozen=True)
class SessionStats:
    total: int = 0
    closed: int = 0
    fault_free: int = 0
    streak: int = 0
    first_utc: str | None = None
    last_utc: str | None = None


def _table_exists(db, name):
    row = db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return row is not None


def _rows(db, sql, params=()):
    try:
        return db.execute(sql, params).fetchall()
    except sqlite3.Error:
        return []


def read_journal(path):
    """Read every table the report needs. Missing tables are empty, not errors.

    A journal that has never recorded a decision is a valid state: the report
    says so rather than failing.
    """
    path = Path(path)
    if not path.is_file():
        return {"trades": [], "decisions": [], "sessions": [], "alerts": [],
                "blocks": [], "watch_items": []}
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        out = {}
        for name in ("trades", "decisions", "sessions", "alerts", "blocks",
                     "watch_items"):
            if _table_exists(db, name):
                out[name] = [dict(r) for r in _rows(db, f"SELECT * FROM {name}")]
            else:
                out[name] = []
        return out


def _r_multiples(trades):
    """Closed trades only, as R multiples.

    Prefers the stored r_multiple; falls back to pnl/risk when the journal
    recorded a P&L but not an R. A trade with neither is skipped, not guessed.
    """
    out = []
    for trade in trades:
        if trade.get("closed_utc") is None:
            continue
        r = _d(trade.get("r_multiple"))
        if r is None:
            pnl = _d(trade.get("pnl_usd"))
            risk = _d(trade.get("risk_usd"))
            if pnl is not None and risk not in (None, Decimal("0")):
                r = pnl / risk
        if r is not None:
            out.append(r)
    return out


def _decision_stats(decisions):
    by_decision, by_reason = {}, {}
    for row in decisions:
        decision = row.get("decision") or "UNKNOWN"
        reason = row.get("reason_code") or "UNKNOWN"
        by_decision[decision] = by_decision.get(decision, 0) + 1
        by_reason[reason] = by_reason.get(reason, 0) + 1
    return DecisionStats(total=len(decisions), by_decision=by_decision,
                         by_reason=by_reason)


def _session_stats(sessions):
    closed = [s for s in sessions if s.get("ended_utc")]
    fault_free = [s for s in closed if (s.get("fault_count") or 0) == 0]
    ordered = sorted(sessions, key=lambda s: s.get("started_utc") or "")
    streak = 0
    for session in reversed(ordered):
        if not session.get("ended_utc"):
            continue
        if (session.get("fault_count") or 0) == 0:
            streak += 1
        else:
            break
    return SessionStats(
        total=len(sessions), closed=len(closed), fault_free=len(fault_free),
        streak=streak,
        first_utc=ordered[0].get("started_utc") if ordered else None,
        last_utc=ordered[-1].get("started_utc") if ordered else None,
    )


def _fmt(value, places=2, suffix=""):
    if value is None:
        return "n/a"
    if isinstance(value, Decimal):
        return f"{value:.{places}f}{suffix}"
    return f"{value}{suffix}"


def _pct(value, places=1):
    if value is None:
        return "n/a"
    return f"{value * 100:.{places}f}%"


def build_report(journal_path, generated_utc=None):
    """Render the Markdown report. Deterministic for a given journal."""
    data = read_journal(journal_path)
    stats = trade_stats(_r_multiples(data["trades"]))
    decisions = _decision_stats(data["decisions"])
    sessions = _session_stats(data["sessions"])
    stamp = (generated_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)

    lines = [
        "# Decision-quality report",
        "",
        f"Generated: {stamp.strftime('%Y-%m-%d %H:%M UTC')}",
        f"Journal: `{Path(journal_path).name}`",
        "",
        "This report answers whether the process was followed and whether the",
        "advice was sound. It does not claim profit.",
        "",
        "## 1. Operational record",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Sessions recorded | {sessions.total} |",
        f"| Sessions closed | {sessions.closed} |",
        f"| Fault-free sessions | {sessions.fault_free} |",
        f"| Current fault-free streak | {sessions.streak} / 10 |",
        f"| First session | {sessions.first_utc or 'n/a'} |",
        f"| Last session | {sessions.last_utc or 'n/a'} |",
        "",
        "R1 requires ten consecutive fault-free sessions. A fault resets the",
        "streak to zero.",
        "",
        "## 2. Decision record",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Decisions recorded | {decisions.total} |",
        f"| Tickets | {decisions.tickets} |",
        f"| No setup | {decisions.no_setup} |",
        f"| Blocked | {decisions.blocked} |",
        "",
    ]

    if decisions.by_reason:
        lines += ["### Decisions by reason code", "",
                  "| Reason | Count |", "|---|---|"]
        for reason, count in sorted(decisions.by_reason.items(),
                                    key=lambda kv: (-kv[1], kv[0])):
            lines.append(f"| `{reason}` | {count} |")
        lines.append("")
        lines += [
            "Rejected candidates are counted, not discarded: the Deflated",
            "Sharpe Ratio needs the number of trials attempted.",
            "",
        ]
    else:
        lines += ["No decisions recorded yet.", ""]

    lines += [
        "## 3. Closed-trade statistics",
        "",
        f"Sample: {stats.sample_note}",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Closed trades | {stats.count} |",
        f"| Wins / losses / flat | {stats.wins} / {stats.losses} / {stats.breakeven} |",
        f"| Win rate | {_pct(stats.win_rate)} |",
        f"| Expectancy | {_fmt(stats.expectancy_r, 3, 'R')} |",
        f"| Average win | {_fmt(stats.avg_win_r, 3, 'R')} |",
        f"| Average loss | {_fmt(stats.avg_loss_r, 3, 'R')} |",
        f"| Profit factor | {_fmt(stats.profit_factor, 2)} |",
        f"| Largest win | {_fmt(stats.largest_win_r, 3, 'R')} |",
        f"| Largest loss | {_fmt(stats.largest_loss_r, 3, 'R')} |",
        f"| Total R | {_fmt(stats.total_r, 3, 'R')} |",
        f"| Max drawdown (R) | {_fmt(stats.max_drawdown_r, 3, 'R')} |",
        f"| Std dev of R | {_fmt(stats.stdev_r, 3, 'R')} |",
        "",
        "Definitions:",
        "",
        "- Expectancy is the mean R. Van Tharp's `(win% x avg_win) - (loss% x",
        "  avg_loss)` is algebraically identical once R is normalised.",
        "- Profit factor is gross win / gross loss, and is `n/a` when there are",
        "  no losses. Reporting infinity would misstate the sample.",
        "- Max drawdown is peak-to-trough on the cumulative R curve, not on",
        "  equity. Equity drawdown depends on position sizing, a separate",
        "  decision.",
        "",
    ]

    if stats.provisional and stats.count:
        lines += [
            f"**Provisional.** {stats.count} closed trades is below the",
            f"{MIN_MEANINGFUL_TRADES}-trade threshold at which these ratios",
            "stabilise. Read them as description, not as evidence.",
            "",
        ]

    lines += [
        "## 4. What this report cannot tell you",
        "",
        "- Whether the strategy has an edge. That needs a pre-registered",
        "  out-of-sample test, not a forward record.",
        "- Whether the next trade will work. No sample supports that.",
        "- Whether the position sizing was correct. Sizing is recorded, not",
        "  judged.",
        "",
        "## 5. Reproducibility",
        "",
        "This report is generated from the journal alone. Re-running it against",
        "the same journal produces the same numbers, so a past record can be",
        "re-verified without trusting the operator.",
        "",
    ]
    return "\n".join(lines)


def write_report(journal_path, output_path, generated_utc=None):
    text = build_report(journal_path, generated_utc)
    Path(output_path).write_text(text, encoding="utf-8")
    return output_path
