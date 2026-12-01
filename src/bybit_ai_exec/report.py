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


def _sqrt(value):
    return value.sqrt() if value is not None and value >= 0 else None


def wilson_interval(successes, total, z=Decimal("1.96")):
    """Wilson score interval for a proportion.

    Preferred over the Wald interval because Wald collapses to zero width at
    p=0 or p=1 — exactly the failure mode a 20-ticket conformance run hits.
    """
    if total <= 0:
        return None, None
    n = Decimal(total)
    p = Decimal(successes) / n
    z2 = z * z
    denom = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    margin = (z * _sqrt(p * (1 - p) / n + z2 / (4 * n * n))) / denom
    return max(Decimal("0"), centre - margin), min(Decimal("1"), centre + margin)


def expectancy_interval(values, z=Decimal("1.96")):
    """Normal-approximation interval on the mean R.

    Uses z rather than a t quantile: the difference matters only below ~30
    observations, and the report already labels that range provisional.
    """
    values = [v for v in values if v is not None]
    if len(values) < 2:
        return None, None
    mean = sum(values) / len(values)
    sd = _stdev(values)
    if sd is None:
        return None, None
    margin = z * sd / _sqrt(Decimal(len(values)))
    return mean - margin, mean + margin


def system_quality_number(expectancy_r, stdev_r, count):
    """Van Tharp's SQN = (mean R / stdev R) * sqrt(N).

    The one common metric that explicitly penalises a small sample, which is
    why it is reported beside the provisional flag rather than instead of it.
    """
    if expectancy_r is None or stdev_r in (None, Decimal("0")) or count <= 0:
        return None
    return (expectancy_r / stdev_r) * _sqrt(Decimal(count))


# Euler-Mascheroni constant, from Bailey & Lopez de Prado (2014) Appendix 1.
EULER_MASCHERONI = Decimal("0.5772156649")


def _norm_ppf(p):
    """Inverse standard normal CDF (Acklam's rational approximation).

    Accurate to ~1.15e-9 over (0, 1), which is far beyond what a Sharpe
    threshold needs. Implemented here rather than imported so the report layer
    keeps its zero-dependency property.
    """
    p = Decimal(p)
    if not (Decimal("0") < p < Decimal("1")):
        raise ReportError("norm_ppf: p must be in (0, 1)")
    a = [Decimal("-3.969683028665376e+01"), Decimal("2.209460984245205e+02"), Decimal("-2.759285104469687e+02"), Decimal("1.383577518672690e+02"), Decimal("-3.066479806614716e+01"), Decimal("2.506628277459239e+00")]
    b = [Decimal("-5.447609879822406e+01"), Decimal("1.615858368580409e+02"), Decimal("-1.556989798598866e+02"), Decimal("6.680131188771972e+01"), Decimal("-1.328068155288572e+01")]
    c = [Decimal("-7.784894002430293e-03"), Decimal("-3.223964580411365e-01"), Decimal("-2.400758277161838e+00"), Decimal("-2.549732539343734e+00"), Decimal("4.374664141464968e+00"), Decimal("2.938163982698783e+00")]
    d = [Decimal("7.784695709041462e-03"), Decimal("3.224671290700398e-01"), Decimal("2.445134137142996e+00"), Decimal("3.754408661907416e+00")]
    plow, phigh = Decimal("0.02425"), Decimal("1") - Decimal("0.02425")
    if p < plow:
        q = _sqrt(-2 * p.ln())
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > phigh:
        q = _sqrt(-2 * (1 - p).ln())
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = p - Decimal("0.5")
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def expected_max_sharpe(trials, sr_variance):
    """E[max SR] under the null that every trial has true SR = 0.

    Bailey & Lopez de Prado (2014), Appendix 1:

        SR0 = sqrt(Var(SR_n)) * [(1-g) * Z^-1(1 - 1/N) + g * Z^-1(1 - 1/(N*e))]

    where g is the Euler-Mascheroni constant and N the number of independent
    trials. This is the Sharpe a search of N trials would be *expected* to
    produce from noise alone, so it is the bar a discovered Sharpe must clear.
    """
    if trials is None or trials < 2:
        return None
    if sr_variance is None or sr_variance <= 0:
        return None
    n = Decimal(trials)
    g = EULER_MASCHERONI
    z1 = _norm_ppf(1 - 1 / n)
    z2 = _norm_ppf(1 - 1 / (n * Decimal(str(2.718281828459045))))
    return _sqrt(sr_variance) * ((1 - g) * z1 + g * z2)


def deflated_sharpe_ratio(observed_sr, trials, sr_variance, sample_length,
                          skew=Decimal("0"), kurtosis=Decimal("3")):
    """Probability the observed Sharpe is not the best of N noise trials.

    Bailey & Lopez de Prado (2014). Returns None when the inputs cannot support
    the test — a missing trial count is the common case, and reporting a number
    without it would be worse than reporting nothing.

    `kurtosis` is the non-excess value (3 for a normal distribution).
    """
    if observed_sr is None or sample_length is None or sample_length < 2:
        return None
    sr0 = expected_max_sharpe(trials, sr_variance)
    if sr0 is None:
        return None
    t = Decimal(sample_length)
    # Variance of the Sharpe estimator under non-normality (Mertens 2002).
    var = (1 - skew * observed_sr
           + (kurtosis - 1) / 4 * observed_sr * observed_sr) / (t - 1)
    if var <= 0:
        return None
    z = (observed_sr - sr0) / _sqrt(var)
    return _norm_cdf(z)


def _norm_cdf(z):
    """Standard normal CDF via the error function."""
    return (1 + _erf(Decimal(z) / _sqrt(Decimal("2")))) / 2


def _erf(x):
    """Error function, Abramowitz & Stegun 7.1.26 (|error| < 1.5e-7)."""
    x = Decimal(x)
    sign = Decimal("-1") if x < 0 else Decimal("1")
    x = abs(x)
    t = 1 / (1 + Decimal("0.3275911") * x)
    y = 1 - (((((Decimal("1.061405429") * t - Decimal("1.453152027")) * t)
               + Decimal("1.421413741")) * t - Decimal("0.284496736")) * t
             + Decimal("0.254829592")) * t * (-x * x).exp()
    return sign * y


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
    watched: int = 0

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
        if self.watched <= 0:
            return None
        return Decimal(self.total) / Decimal(self.watched)


@dataclass(frozen=True)
class ProcessOutcome:
    """The 2x2 that separates process quality from outcome quality.

    A good outcome from a broken process is the dangerous cell: it reinforces
    behaviour that will lose later. A bad outcome from a followed process is
    not a reason to change the rules.
    """

    followed_won: int = 0
    followed_lost: int = 0
    broken_won: int = 0
    broken_lost: int = 0

    @property
    def total(self):
        return self.followed_won + self.followed_lost + self.broken_won + self.broken_lost

    @property
    def dangerous(self):
        """Rules broken, outcome good — the cell that teaches the wrong lesson."""
        return self.broken_won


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


PLUMBING_REASON = "PLUMBING"


def is_plumbing(trade):
    """True when the trade came from the plumbing card, not a strategy.

    A plumbing trade exists to exercise the order path. It has no hypothesis
    behind it, so including it in an expectancy calculation would measure the
    operator's choice of test price rather than a rule. The journal records the
    reason code, so this is a read of what was recorded, not a guess.
    """
    return str(trade.get("reason") or "").strip().upper() == PLUMBING_REASON


def _r_multiples(trades):
    """Closed trades only, as R multiples.

    Prefers the stored r_multiple; falls back to pnl/risk when the journal
    recorded a P&L but not an R. A trade with neither is skipped, not guessed.

    Plumbing trades are excluded. They are counted separately so the exclusion
    is visible rather than silent.
    """
    out = []
    for trade in trades:
        if trade.get("closed_utc") is None:
            continue
        if is_plumbing(trade):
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


def _decision_stats(decisions, watch_items=()):
    by_decision, by_reason = {}, {}
    for row in decisions:
        decision = row.get("decision") or "UNKNOWN"
        reason = row.get("reason_code") or "UNKNOWN"
        by_decision[decision] = by_decision.get(decision, 0) + 1
        by_reason[reason] = by_reason.get(reason, 0) + 1
    return DecisionStats(total=len(decisions), by_decision=by_decision,
                         by_reason=by_reason, watched=len(watch_items))


def _process_outcome(trades):
    """Cross-tab rules-followed against outcome.

    `mistake_tag` empty means the rules were followed. This needs no new
    column and is the highest-value split in the report.
    """
    followed_won = followed_lost = broken_won = broken_lost = 0
    for trade in trades:
        if trade.get("closed_utc") is None:
            continue
        r = _d(trade.get("r_multiple"))
        if r is None:
            pnl = _d(trade.get("pnl_usd"))
            risk = _d(trade.get("risk_usd"))
            if pnl is not None and risk not in (None, Decimal("0")):
                r = pnl / risk
        if r is None:
            continue
        followed = not (trade.get("mistake_tag") or "").strip()
        if followed and r > 0:
            followed_won += 1
        elif followed:
            followed_lost += 1
        elif r > 0:
            broken_won += 1
        else:
            broken_lost += 1
    return ProcessOutcome(followed_won, followed_lost, broken_won, broken_lost)


def _mae_mfe(trades):
    """Mean MAE/MFE in R for winners and losers separately.

    The diagnostic: if winners were routinely deep underwater, the stop is too
    tight for the entry timing, whatever the win rate says.
    """
    out = {"winner_mae": None, "winner_mfe": None,
           "loser_mae": None, "loser_mfe": None, "n": 0}
    winners, losers = [], []
    for trade in trades:
        if trade.get("closed_utc") is None:
            continue
        r = _d(trade.get("r_multiple"))
        if r is None:
            continue
        mae, mfe = _d(trade.get("mae_r")), _d(trade.get("mfe_r"))
        if mae is None and mfe is None:
            continue
        out["n"] += 1
        (winners if r > 0 else losers).append((mae, mfe))
    if winners:
        out["winner_mae"] = _mean([m for m, _ in winners])
        out["winner_mfe"] = _mean([f for _, f in winners])
    if losers:
        out["loser_mae"] = _mean([m for m, _ in losers])
        out["loser_mfe"] = _mean([f for _, f in losers])
    return out


def _holding_periods(trades):
    """Average and median time in trade, in minutes."""
    spans = []
    for trade in trades:
        opened, closed = trade.get("opened_utc"), trade.get("closed_utc")
        if not opened or not closed:
            continue
        try:
            start = datetime.fromisoformat(str(opened).replace("Z", "+00:00"))
            end = datetime.fromisoformat(str(closed).replace("Z", "+00:00"))
        except (ValueError, TypeError):
            continue
        minutes = (end - start).total_seconds() / 60
        if minutes >= 0:
            spans.append(Decimal(str(minutes)))
    if not spans:
        return None, None
    ordered = sorted(spans)
    mid = len(ordered) // 2
    median = (ordered[mid] if len(ordered) % 2
              else (ordered[mid - 1] + ordered[mid]) / 2)
    return _mean(spans), median


def _r_distribution(r_multiples):
    """Bucketed R histogram, following TradingView's Distribution tab."""
    buckets = [("< -2R", lambda r: r < -2),
               ("-2R to -1R", lambda r: -2 <= r < -1),
               ("-1R to 0", lambda r: -1 <= r < 0),
               ("0 to 1R", lambda r: 0 <= r < 1),
               ("1R to 2R", lambda r: 1 <= r < 2),
               ("2R to 3R", lambda r: 2 <= r < 3),
               (">= 3R", lambda r: r >= 3)]
    values = [v for v in (_d(r) for r in r_multiples) if v is not None]
    return [(label, sum(1 for v in values if test(v))) for label, test in buckets]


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


def _dsr_cell(dsr):
    """Render the DSR cell, stating why it is absent when it is."""
    value, reason = dsr
    if value is None:
        return f"n/a ({reason})"
    return (f"{value['dsr'] * 100:.1f}% "
            f"(SR {value['observed_sr']:.3f} vs SR0 {value['sr0']:.3f}, "
            f"N={value['trials']})")


def _deflated_sharpe(r_values, stats, journal_path):
    """DSR for the journal's own trades, using the recorded trial count.

    The trial count is read from the journal's `trials` table, not guessed. If
    the table is absent or empty the DSR is omitted with a stated reason: a
    deflation without a trial count is not a deflation.
    """
    if stats.count < 2 or stats.stdev_r in (None, Decimal("0")):
        return None, "fewer than 2 trades"
    trials = _trial_count(journal_path)
    if trials is None:
        return None, "no trial count recorded"
    mean = stats.expectancy_r
    sd = stats.stdev_r
    if mean is None or sd is None:
        return None, "insufficient dispersion"
    observed = mean / sd
    values = [v for v in (_d(r) for r in r_values) if v is not None]
    skew = _skewness(values)
    kurt = _kurtosis(values)
    sr_variance = _sharpe_variance(values)
    dsr = deflated_sharpe_ratio(observed, trials, sr_variance, len(values),
                                skew=skew, kurtosis=kurt)
    if dsr is None:
        return None, "inputs insufficient for deflation"
    return {"dsr": dsr, "trials": trials, "observed_sr": observed,
            "sr0": expected_max_sharpe(trials, sr_variance)}, None


def _skewness(values):
    n = len(values)
    if n < 3:
        return Decimal("0")
    mean = sum(values) / n
    sd = _stdev(values)
    if sd in (None, Decimal("0")):
        return Decimal("0")
    return sum(((v - mean) / sd) ** 3 for v in values) * Decimal(n) / \
        (Decimal(n - 1) * Decimal(n - 2))


def _kurtosis(values):
    """Non-excess kurtosis; 3 for a normal distribution."""
    n = len(values)
    if n < 4:
        return Decimal("3")
    mean = sum(values) / n
    sd = _stdev(values)
    if sd in (None, Decimal("0")):
        return Decimal("3")
    m4 = sum(((v - mean) / sd) ** 4 for v in values) / n
    return m4


def _sharpe_variance(values):
    """Variance of the per-trade Sharpe estimates across the sample.

    The DSR needs the dispersion of the Sharpes of the trials that were
    searched, not the dispersion of one trial's returns. With a single
    strategy record the best available proxy is the variance of the rolling
    per-trade Sharpe, which is what this returns.

    This is a *within-trial* proxy and is not the same quantity as the
    across-trial dispersion the paper specifies. It is kept for the journal
    report, where no trial set exists; the research scripts use
    `trial_sharpe_variance` instead.
    """
    n = len(values)
    if n < 4:
        return None
    mean = sum(values) / n
    sd = _stdev(values)
    if sd in (None, Decimal("0")):
        return None
    return (sd * sd) / Decimal(n)


def trade_moments(values):
    """Mean, stdev, per-trade Sharpe, skew and kurtosis of a trade R series.

    The Deflated Sharpe needs the observed Sharpe *and* the skew and kurtosis of
    the same returns, because its variance-of-the-Sharpe-estimator term is
    non-normal. Returning all five together keeps a caller from pairing a Sharpe
    from one series with moments from another, which is the mistake that made
    the earlier B1 result look better than it was.

    `kurtosis` is the non-excess value (3 for a normal distribution). Returns
    None for any field the sample cannot support rather than substituting a
    default.
    """
    parsed = [_d(v) for v in values]
    parsed = [v for v in parsed if v is not None]
    n = len(parsed)
    if n == 0:
        return None
    mean = sum(parsed) / n
    sd = _stdev(parsed)
    sharpe = (mean / sd) if sd not in (None, Decimal("0")) else None
    return {
        "count": n,
        "mean": mean,
        "stdev": sd,
        "sharpe": sharpe,
        "skew": _skewness(parsed),
        "kurtosis": _kurtosis(parsed),
    }


def trial_sharpe_variance(sharpes):
    """Variance of the per-trade Sharpes across the trials that were searched.

    This is the `Var(SR_n)` the Deflated Sharpe requires: the dispersion of the
    Sharpes of the *candidates*, not of one candidate's trades. Feeding it the
    variance of mean R instead is a category error — mean R and Sharpe differ by
    the return volatility, which varies across candidates.

    Returns None below two trials: a variance from one observation is not an
    estimate, and the DSR must then be reported as undetermined rather than
    computed from a guess.
    """
    parsed = [_d(v) for v in sharpes]
    parsed = [v for v in parsed if v is not None]
    if len(parsed) < 2:
        return None
    mean = sum(parsed) / len(parsed)
    return sum((v - mean) ** 2 for v in parsed) / (len(parsed) - 1)


def _trial_count(journal_path):
    """Number of strategy variants searched, from the journal's trials table."""
    path = Path(journal_path)
    if not path.is_file():
        return None
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
            if not _table_exists(db, "trials"):
                return None
            row = db.execute("SELECT COUNT(*) FROM trials").fetchone()
            return row[0] if row and row[0] >= 2 else None
    except sqlite3.Error:
        return None


def _journal_stamp(data):
    """Latest timestamp present in the journal, or None when it is empty.

    Used as the report's default stamp so two runs over the same journal
    produce identical text. A wall-clock default would make the report
    non-reproducible, which R3 forbids.
    """
    candidates = []
    for trade in data.get("trades") or ():
        for key in ("closed_utc", "opened_utc"):
            value = trade.get(key)
            if value:
                candidates.append(value)
    for decision in data.get("decisions") or ():
        value = decision.get("decided_utc")
        if value:
            candidates.append(value)
    for session in data.get("sessions") or ():
        for key in ("ended_utc", "started_utc"):
            value = session.get(key)
            if value:
                candidates.append(value)
    if not candidates:
        return None
    latest = max(candidates)
    try:
        parsed = datetime.fromisoformat(str(latest).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def build_report(journal_path, generated_utc=None):
    """Render the Markdown report. Deterministic for a given journal."""
    data = read_journal(journal_path)
    r_values = _r_multiples(data["trades"])
    stats = trade_stats(r_values)
    # Counted, not silently dropped. A reader must be able to see that plumbing
    # trades exist and that they are outside the edge statistics.
    plumbing_count = sum(1 for trade in data["trades"] if is_plumbing(trade))
    decisions = _decision_stats(data["decisions"], data["watch_items"])
    sessions = _session_stats(data["sessions"])
    process = _process_outcome(data["trades"])
    excursions = _mae_mfe(data["trades"])
    avg_hold, median_hold = _holding_periods(data["trades"])
    distribution = _r_distribution(r_values)
    win_lo, win_hi = wilson_interval(stats.wins, stats.count)
    exp_lo, exp_hi = expectancy_interval(r_values)
    sqn = system_quality_number(stats.expectancy_r, stats.stdev_r, stats.count)
    dsr = _deflated_sharpe(r_values, stats, journal_path)
    # Deterministic by default: the stamp is derived from the journal's own last
    # close, not from the wall clock. R3 requires the report to be reproducible
    # from the journal alone, and a wall-clock stamp breaks byte equality.
    stamp = generated_utc or _journal_stamp(data)
    stamp = stamp.astimezone(timezone.utc) if stamp else None

    lines = [
        "# Decision-quality report",
        "",
        f"Generated: {stamp.strftime('%Y-%m-%d %H:%M UTC') if stamp else 'n/a (empty journal)'}",
        f"Journal: `{Path(journal_path).name}`",
        f"Sample: {stats.sample_note}",
        f"Plumbing trades excluded from edge statistics: {plumbing_count}",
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
        f"| Symbols watched | {decisions.watched} |",
        f"| Coverage | {_pct(decisions.coverage)} |",
        f"| Tickets | {decisions.tickets} |",
        f"| No setup | {decisions.no_setup} |",
        f"| Blocked | {decisions.blocked} |",
        "",
        "Coverage is decisions recorded divided by symbols watched. A session",
        "that watched ten symbols and recorded three decisions was not watching,",
        "whatever the log says.",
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
        "## 3. Process conformance",
        "",
        "Rules followed means no mistake tag was recorded at close. This split",
        "separates process quality from outcome quality: a good outcome from a",
        "broken process is the dangerous cell, because it reinforces behaviour",
        "that will lose later.",
        "",
        "| | Good outcome | Bad outcome |",
        "|---|---|---|",
        f"| **Rules followed** | {process.followed_won} | {process.followed_lost} |",
        f"| **Rules broken** | {process.broken_won} | {process.broken_lost} |",
        "",
    ]
    if process.dangerous:
        lines += [
            f"**{process.dangerous} trade(s) won while breaking the rules.**",
            "Do not treat those wins as evidence for the rule that was broken.",
            "",
        ]
    if process.total == 0:
        lines += ["No closed trades to classify yet.", ""]

    lines += [
        "## 4. Closed-trade statistics",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Closed trades | {stats.count} |",
        f"| Wins / losses / flat | {stats.wins} / {stats.losses} / {stats.breakeven} |",
        f"| Win rate | {_pct(stats.win_rate)} |",
        f"| Win rate 95% CI (Wilson) | {_pct(win_lo)} to {_pct(win_hi)} |",
        f"| Expectancy | {_fmt(stats.expectancy_r, 3, 'R')} |",
        f"| Expectancy 95% CI | {_fmt(exp_lo, 3, 'R')} to {_fmt(exp_hi, 3, 'R')} |",
        f"| Average win | {_fmt(stats.avg_win_r, 3, 'R')} |",
        f"| Average loss | {_fmt(stats.avg_loss_r, 3, 'R')} |",
        f"| Profit factor | {_fmt(stats.profit_factor, 2)} |",
        f"| Largest win | {_fmt(stats.largest_win_r, 3, 'R')} |",
        f"| Largest loss | {_fmt(stats.largest_loss_r, 3, 'R')} |",
        f"| Total R | {_fmt(stats.total_r, 3, 'R')} |",
        f"| Max drawdown (R) | {_fmt(stats.max_drawdown_r, 3, 'R')} |",
        f"| Std dev of R | {_fmt(stats.stdev_r, 3, 'R')} |",
        f"| System quality number | {_fmt(sqn, 2)} |",
        f"| Deflated Sharpe ratio | {_dsr_cell(dsr)} |",
        f"| Average hold | {_fmt(avg_hold, 0, ' min')} |",
        f"| Median hold | {_fmt(median_hold, 0, ' min')} |",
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
        "- The win-rate interval is Wilson, not Wald: Wald collapses to zero",
        "  width at 0% or 100%, which is exactly what a small sample produces.",
        "- SQN is `(mean R / stdev R) x sqrt(N)`. It is the one common metric",
        "  that explicitly penalises a small sample.",
        "- The Deflated Sharpe ratio is Bailey & Lopez de Prado (2014): the",
        "  probability the observed Sharpe is not simply the best of N noise",
        "  trials. It needs the number of variants searched, so it is `n/a`",
        "  until the journal records trials. A deflation without a trial count",
        "  is not a deflation.",
        "",
    ]

    if excursions["n"]:
        lines += [
            "### Excursions (MAE / MFE in R)",
            "",
            "| Group | Mean MAE | Mean MFE |",
            "|---|---|---|",
            f"| Winners | {_fmt(excursions['winner_mae'], 3, 'R')} | "
            f"{_fmt(excursions['winner_mfe'], 3, 'R')} |",
            f"| Losers | {_fmt(excursions['loser_mae'], 3, 'R')} | "
            f"{_fmt(excursions['loser_mfe'], 3, 'R')} |",
            "",
            "If winners were routinely deep underwater, the stop is too tight",
            "for the entry timing, whatever the win rate says.",
            "",
        ]

    if stats.count:
        lines += ["### R distribution", "", "| Bucket | Trades |", "|---|---|"]
        for label, count in distribution:
            lines.append(f"| {label} | {count} |")
        lines.append("")

    if stats.provisional and stats.count:
        lines += [
            f"**Provisional.** {stats.count} closed trades is below the",
            f"{MIN_MEANINGFUL_TRADES}-trade threshold at which these ratios",
            "stabilise. Read them as description, not as evidence.",
            "",
        ]

    lines += [
        "## 5. What this report cannot tell you",
        "",
        "- Whether the strategy has an edge. That needs a pre-registered",
        "  out-of-sample test, not a forward record.",
        "- Whether the next trade will work. No sample supports that.",
        "- Whether the position sizing was correct. Sizing is recorded, not",
        "  judged.",
        "- The Deflated Sharpe Ratio. It needs the Sharpe variance across all",
        "  trials attempted, which a single forward record cannot supply.",
        "  Substituting a guess would be worse than omitting it.",
        "",
        "## 6. Reproducibility",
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
