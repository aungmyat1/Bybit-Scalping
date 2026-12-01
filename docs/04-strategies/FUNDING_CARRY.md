# Funding carry (long spot / short perpetual)

Status: candidate, not backtested. No code, no trial in the ledger, no result. Spot-leg availability on Bybit Demo is UNVERIFIED.
Source of truth: [PROFIT_FIRST_PLAN.md](../06-plans/PROFIT_FIRST_PLAN.md) (source 2 and Track C) and the data files in `data/`.

## 1. Idea

Hold equal notional long spot and short linear perpetual on the same asset, so price
exposure cancels, and collect the funding that the perpetual's shorts receive when
the funding rate is positive (and pay it when negative). It is carry, not a
price prediction, so it does not depend on a signal edge. It still has costs and
risks that must be netted before any claim: see section 4.

No expected return is stated here. Nothing in the repository has measured one.

## 2. Data already in the repository

| File | Rows | First settlement (UTC) | Last settlement (UTC) | Source |
|---|---:|---|---|---|
| `data/BTCUSDT_funding.csv` | 6800 | 2020-09-17 00:00 | 2026-12-01 08:00 | `BTCUSDT_funding_manifest.json` |
| `data/ETHUSDT_funding.csv` | 6697 | 2020-10-21 08:00 | 2026-12-01 08:00 | `ETHUSDT_funding_manifest.json` |
| `data/SOLUSDT_funding.csv` | 6304 | 2021-06-29 08:00 | 2026-12-01 08:00 | `SOLUSDT_funding_manifest.json` |

- Columns: `funding_utc, symbol, funding_rate` (rate per settlement, as returned by `GET /v5/market/funding/history`, category `linear`).
- Producer: `scripts/fetch_funding.py`; each manifest carries `csv_sha256`, `rows`, `raw_pages`, and the source URL.
- Interval: 8 hours. Checked against the files: BTC has 6799 consecutive gaps of 8 h and no other; ETH has 6696 of 8 h and no other. SOL has 5823 gaps of 8 h and 480 gaps of 2 h, all between 2022-11-10 08:00 and 2022-12-20 08:00 UTC. The 2 h stretch is unexplained in the repository; a backtest must settle per row timestamp and not assume three settlements a day, and the SOL interval change must be investigated against the exchange before it is used.
- The funding files are not covered by `verify_data.py` as far as this page verified; the manifest hashes exist, but no gap check on funding was found.

## 3. What must be measured

| Item | Why | Where it comes from |
|---|---|---|
| Gross funding collected, per symbol, per period | The only income | `data/*_funding.csv` (rate times position notional at each settlement timestamp) |
| Funding sign changes | Negative periods cost the short leg | Same files |
| Two-leg fees | Opening and closing both legs, four fills per round trip | `costs.py` fee constants for the perpetual; spot fee schedule must be read from Bybit, not assumed |
| Slippage on both legs | Two instruments, two books | Measured Demo fills ([execution_costs.py](../../src/bybit_ai_exec/execution_costs.py)) |
| Basis drift | Spot and perpetual prices diverge between entry and exit; this is P&L on the pair | Needs spot bars (not in `data/`) alongside perpetual bars |
| Spot-leg cost | Borrow cost if the spot leg were margin-funded; capital lock-up if fully paid | Bybit documentation; not measured |
| Margin and liquidation risk on the short perpetual | A price rise consumes perpetual margin while spot gains are not margin | Exchange rules; position sizing is owner-managed and outside this card |
| Rebalancing cost | Delta drifts as prices move | Not modelled anywhere |
| Spot-leg availability on Bybit Demo | If Demo has no spot trading, the pair cannot be forward-tested here | UNVERIFIED. Check C2 in PROFIT_FIRST_PLAN.md. Result is to be reported as found, not assumed |

Missing from the repository today: spot bars, a spot fee model, a carry backtest
script, and any funding-aware code (`costs.net_ev_r` has a `funding_r` parameter but
nothing feeds it; `RUNBOOK.md` states funding and transfers are not implemented).

## 4. Pass criteria

Defined by [GATES.md](../03-methodology/GATES.md) (thresholds currently in `src/bybit_ai_exec/gates.py`). Applied to carry:

| Gate | Requirement as stated in `gates.py` | Carry-specific reading |
|---|---|---|
| V0 | Round-trip cost at or below 15% of risk at the median stop | Carry has no stop in the usual sense. The cost test must be restated before the run: round-trip cost of four fills against funding collected over the expected holding period. The restatement is a pre-registration decision |
| V1 | At least 100 pooled trades over 3 or more years including a bull and a bear leg | Trade count is not the natural unit for carry; define the unit (for example, one holding period) in the pre-registration. The data spans 2020-2026 on BTC |
| V2 | Net mean above 0 at 1.5 times costs, bootstrap lower bound above 0, DSR at least 95% | Net of both legs' fees, slippage and basis P&L |
| V3 | 70% of neighbouring parameter cells net-positive | Parameters: entry threshold on funding rate, minimum holding time, symbol |
| V4 | Pooled out-of-sample net above 0 and 60% of folds positive | Chronological folds; funding regimes differ by year |
| V5 | Positive after removing the three best trades; not carried by one side | Reading: not carried by a few high-funding episodes |
| V6, V7 | Drawdown within the owner's tolerance; 60 days and 20 signals forward on Demo | V7 requires the spot leg to exist on Demo |

Process requirements (from PROFIT_FIRST_PLAN.md Track C): record the backtest as one
trial in the ledger before deflating it, with the grid fixed before the run and a
pre-registration hash ([preregistration.py](../../src/bybit_ai_exec/preregistration.py)).

## 5. Known risks to state in any result

- Funding rates are not guaranteed; they are positive in some periods and negative in others.
- Exchange, counterparty and transfer risk on holding spot and a perpetual in the same account.
- A hedge that is only approximately delta-neutral carries basis risk.
- Owner-managed risk sizing is outside this card; any sizing is the owner's decision.

Last verified against code: 2026-12-02
