# Spec and pre-registration schema

Source of truth: `src/bybit_ai_exec/spec.py`, `src/bybit_ai_exec/preregistration.py`, `src/bybit_ai_exec/operate.py`, `specs/*.json`, `specs/*.sha256`

Two different JSON artifacts live in `specs/`:

| Artifact | Module | Purpose | Pin |
|---|---|---|---|
| Strategy spec | `spec.py` | The frozen rule set a runner session and its tickets are judged against | separate `<name>.sha256` file next to the JSON |
| Pre-registration | `preregistration.py` | Hypothesis, grid and kill criteria committed before a research run | `sha256` field inside the JSON |

## Strategy spec (`spec.py`)

`SPEC_SCHEMA_VERSION = 1`. It changes only when the schema changes shape, not when a value changes.

### Fields

All of these are required (`REQUIRED_FIELDS`).

| Field | Type | Validation |
|---|---|---|
| schema_version | integer | must equal 1 |
| spec_id | string | non-empty |
| strategy | string | non-empty; must be a key of `operate.RULES` to run (`opening_range_fade`, `ema_pullback`, `hourly_box_sweep`, `failed_daily_level`, `vwap_bounce`, `sweep_continuation`, `reversal_zone`, `trend_following`) |
| category | string | one of `linear`, `inverse`, `spot` |
| symbol | string | non-empty |
| timeframe | string | non-empty; `operate.py` accepts `M<minutes>` or `H<hours>` and requires it to equal the bar interval in use |
| params | object | any object; values are strings for numbers so the hash is stable. `operate.make_rule` coerces numeric strings to Decimal and translates names via `PARAM_ALIASES` (for `opening_range_fade`: `min_range_to_atr` to `min_ratio`, `max_range_to_atr` to `max_ratio`); an untranslated unknown key is passed to the strategy and fails there |
| cost | object | see below |
| windows | list | non-empty; the runner supports only `london_open` and `us_equity_open` |

`cost` object (all four required):

| Field | Type | Validation |
|---|---|---|
| min_stop_frac | decimal string | finite, greater than 0; minimum stop width as a fraction of price |
| max_cost_r | decimal string | finite, greater than 0; cap on round-trip cost in R |
| entry_is_maker | boolean | must be a real bool |
| exit_is_maker | boolean | must be a real bool |

Extra top-level keys are not rejected by `validate`; they are included in the hash.

### Hash rule

The identity of a spec is `sha256(canonical(payload))` as lowercase hex, where `canonical` is `json.dumps` with sorted keys, separators `(",", ":")`, `ensure_ascii=True`, UTF-8, with Decimals rendered as strings. Consequences:

- Whitespace and key order in the file do not matter. The committed `specs/orf-btcusdt-m15-v1.json` is pretty-printed, so the SHA-256 of the file bytes is not the spec hash. Only `spec.save()` writes canonical bytes, in which case file hash and spec hash coincide.
- Any value change changes the hash. Number-valued fields are strings in the committed spec, so `"2"` and `2` hash differently.

### Pin and verification

- The pin is a file with the same stem and a `.sha256` suffix (`Path.with_suffix(".sha256")`), containing 64 lowercase hex characters, read as ASCII and stripped. A missing file, wrong length or non-hex content raises `SpecError`.
- `load_pinned(path, pin_path=None)` loads and validates the spec, then `verify_pin`; a mismatch raises `SpecError` (fail closed, never a warning). It returns `(spec, pinned_hash)`.
- `load(path)` validates but does not check any pin.
- `check_viability_floor(spec, round_trip_cost)` requires `min_stop_frac >= round_trip_cost / max_cost_r`; otherwise `SpecError`.
- `StrategySpec.pin()` returns `{"spec_id", "sha256"}`.

### How a spec reaches the order path

1. `cli.py session --spec <path>` (default `specs/orf-btcusdt-m15-v1.json`) loads the spec with `load`, and passes its hash as `pinned_sha256` to `operate.py`.
2. `operate.py` calls `load_pinned(spec_path)` and requires the supplied hash to equal the committed `.sha256` file; this is where editing the JSON without updating the pin file is caught. It then checks the strategy is implemented, the bar interval matches `timeframe`, the account limits permit the symbol, and the bar file matches its manifest (see [DATA_DICTIONARY.md](DATA_DICTIONARY.md)).
3. `Runner.open` (`runner.py`) calls `verify_pin` again before opening the session, checks `check_viability_floor` against the cost model, and rejects unsupported windows and watch items for another symbol.
4. When a rule finds a setup the `DecisionRecord` must carry `spec_sha256` (64 lowercase hex) or construction raises; it is stored in `decisions.spec_sha256` (see [JOURNAL_SCHEMA.md](JOURNAL_SCHEMA.md)).
5. The confirm path reads the latest TICKET row and builds a `Ticket`, which requires a non-empty `spec_sha256`, then continues to the human confirmation described in [TICKET_CONFIRM.md](../02-architecture/TICKET_CONFIRM.md) and [SUBMISSION.md](../02-architecture/SUBMISSION.md). The order path itself does not re-verify the spec; the pin is verified at session open.
6. `scripts/readiness.py` loads the pinned spec and counts tickets whose `spec_sha256` equals the spec hash (R2).

## Existing files in `specs/`

| File | Kind | Content |
|---|---|---|
| `orf-btcusdt-m15-v1.json` | strategy spec | `spec_id` `orf-btcusdt-m15-v1`, strategy `opening_range_fade`, linear BTCUSDT, timeframe `M15`, params `range_bars 1`, `max_bars 10`, `min_rr "2"`, `min_range_to_atr "0.15"`, `max_range_to_atr "0.85"`; cost `min_stop_frac "0.006"`, `max_cost_r "0.15"`, both legs maker; windows `london_open`, `us_equity_open` |
| `orf-btcusdt-m15-v1.sha256` | pin | `eda017999da05b80f120d07ac865c44eba091e9f0ee64f64e7cac75400ab6a99`; equals the computed spec hash at the time of verification |
| `scalping-feasibility-v1.json` | pre-registration | Method A (hourly box sweep) registration, see below. It is not a strategy spec and has no `.sha256` file; its hash is the embedded `sha256` field. |

## Pre-registration (`preregistration.py`)

A `PreRegistration` is a frozen dataclass; all nine fields are required and non-blank after stripping.

| Field | Type | Rule |
|---|---|---|
| candidate_id | string | required |
| hypothesis | string | required |
| why_the_edge_should_exist | string | required |
| rules | string | required |
| grid | list of objects | non-empty, at most `MAX_CELLS = 12` cells; each cell is normalised to sorted `(key, value)` string pairs |
| kill_criteria | list of strings | blanks dropped; at least one must remain |
| dataset_id | string | required |
| spec_sha256 | string | required (not validated as hex) |
| cost_model_version | string | required |

Hash: `sha256` of `json.dumps(canonical, sort_keys=True, separators=(",", ":"))` UTF-8 over the nine fields, where `grid` is a list of dicts. The file adds a tenth key, `sha256`, holding that hash; it is excluded when hashing. `write` creates the file (indent 2, sorted keys). `load` raises `PreRegistrationError` if the file is missing, not JSON, has no `sha256`, or its content no longer hashes to the recorded value. `verify(path, expected)` additionally compares against a hash committed elsewhere.

`specs/scalping-feasibility-v1.json`: candidate `scalping-feasibility-v1`, cost model `costs-v1`, dataset `btcusdt-2025-10-20-2026-11-30`, six grid cells (`box_bars` 1 or 2 times `target` 1, 1.5, 2), four kill criteria (fewer than 50% of setups clear the maker floor; net expectancy at or below 0 after 1.5x costs; 90% bootstrap lower bound not above 0; Deflated Sharpe below 95% over the registered trial count), embedded hash `efbdea4bc8ede6178e0f78b1206bfe4a0708d06b7d4eb0f3b071feed2125705e`. Its `spec_sha256` field is 64 zeros, a placeholder, because no strategy spec existed for it. `scripts/scalping_feasibility.py` writes the trials it runs to the ledger with this registration's hash as their `spec_sha256`; see [TRIAL_LEDGER.md](../03-methodology/TRIAL_LEDGER.md).

Last verified against code: 2026-12-02
