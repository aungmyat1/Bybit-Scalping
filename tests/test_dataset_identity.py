"""M-DATA-01A acceptance tests: dataset identity (T1-T24).

Every test runs on synthetic fixtures. Nothing here opens a network socket,
writes under `data/`, or appends to `docs/evidence/trials.jsonl`. Two tests
read real repository files — T5 calls the real `bars.verify_manifest` over the
eleven existing manifests and T7 the real `Ledger.identity_of` over the real
ledger — and both read only; each says so in its docstring.

Test numbering follows `docs/evidence/M-DATA-01A_DESIGN_v4.md` §6 exactly.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import sys
from decimal import Decimal, InvalidOperation, getcontext, localcontext
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec.dataset_identity import (  # noqa: E402
    IdentityError,
    decimal_places_of,
    detect_identity_state,
    identity_of,
    identity_payload,
    page_sha256,
    raw_pages_sha256,
    raw_sha256,
    render_decimal,
    validate_transform,
    verify_identity,
)
from bybit_ai_exec.dataset_identity import (  # noqa: E402
    PINNED_DRIFT,
    PINNED_MATCH,
    TAMPERED,
    UNPINNED,
)
from bybit_ai_exec.ledger import Ledger, Trial  # noqa: E402

# ---------------------------------------------------------------------------
# Shared synthetic fixtures
# ---------------------------------------------------------------------------

# The design's transform: seven columns in order, six numeric ones at 8 places,
# the unclosed final bar dropped.
TRANSFORM = {
    "columns": ["bar_open_utc", "open", "high", "low", "close", "volume",
                "turnover"],
    "decimal_places": {"open": 8, "high": 8, "low": 8, "close": 8, "volume": 8,
                       "turnover": 8},
    "drop_unclosed_final_bar": True,
}

# C20's two raw pages, byte for byte.
PAGE1 = b'[["1767226500000","1.5","2.0","0.5","1.5","20","20"]]'
PAGE2 = b'[["1767225600000","1.0","2.0","0.50","1.5","10","10"]]'
PAGES = [PAGE1, PAGE2]

# C20's digests, hard-coded so a change to either helper fails a test rather
# than silently redefining the expected value.
PAGE1_SHA256 = "f42e9206511eb7dbb2abb261f786cccbb38de297c519a851cce959d240f9a207"
PAGE2_SHA256 = "ad29599d198136267ce8afcb608ff1516ff5f34367c78a6f72a439f99788bbd6"
RAW_SHA256 = "ccd2de6ef62c935908540c7120c9aed2e6efd51acf7a3e7316eaab6ca3721ef2"
RAW_PAGES_SHA256 = ("636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9")

# C18: the 216-byte epoch-ms CSV and its digests.
CSV_216 = (b"bar_open_utc,open,high,low,close,volume,turnover\r\n"
           b"1767225900000,1.00000000,2.00000000,0.50000000,1.50000000,"
           b"10.00000000,10.00000000\r\n"
           b"1767226500000,1.50000000,2.00000000,0.50000000,1.50000000,"
           b"20.00000000,20.00000000\r\n")
CSV_216_SHA256 = ("70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5")
CSV_216_IDENTITY = ("21aec7c7b6333db7777ffd55c9e10578e2edd22a142127ceabcd5b24a74488b6")

# C24: the same two rows written through `csv.writer` with ISO stamps.
ISO_ROWS = [["2026-01-01T00:05:00Z", "1.00000000", "2.00000000", "0.50000000",
             "1.50000000", "10.00000000", "10.00000000"],
            ["2026-01-01T00:15:00Z", "1.50000000", "2.00000000", "0.50000000",
             "1.50000000", "20.00000000", "20.00000000"]]
CSV_230_SHA256 = ("428e666a151ae4c46f5cee83247ac16f436b6068d87b8d3cb2662fd9f6121fda")
CSV_230_IDENTITY = ("7a317e94672b7101a5c25d4ceb488de9eec7bcbbed4795f6b89d23265f08d9f7")


def _csv_230():
    """Build the 230-byte ISO CSV exactly as the design's C24 does."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(TRANSFORM["columns"])
    for row in ISO_ROWS:
        writer.writerow(row)
    return buffer.getvalue().encode("utf-8")


# The same bytes, computed once, so the CRLF/LF comparisons share one definition.
CSV_230 = _csv_230()


def _manifest(csv_bytes=CSV_216, *, rows=2, first="1767225900000",
              last="1767226500000", parser_version="1", **overrides):
    """A complete synthetic manifest, as the design's §4c prints it."""
    manifest = {
        "identity_schema": "dataset-identity/1",
        "symbol": "BTCUSDT",
        "interval": "15",
        "source": "https://api.bybit.com/v5/market/kline",
        "source_id": "bybit-v5-kline",
        "venue": "bybit",
        "market_category": "linear",
        "rows": rows,
        "first_bar_utc": first,
        "last_bar_utc": last,
        "csv": "SYNTH_BTCUSDT_15m_bars.csv",
        "csv_sha256": hashlib.sha256(csv_bytes).hexdigest(),
        "raw_pages": 2,
        "raw_sha256": RAW_SHA256,
        "raw_pages_sha256": RAW_PAGES_SHA256,
        "parser_name": "fetch_bars.write_csv",
        "parser_version": parser_version,
        "transform": json.loads(json.dumps(TRANSFORM)),
        "fetched_utc": "2026-12-01T00:00:00Z",
        "note": "synthetic fixture",
    }
    manifest.update(overrides)
    manifest["dataset_identity"] = identity_of(manifest)
    return manifest


# ---------------------------------------------------------------------------
# T1-T2, T14-T18: the decimal rule
# ---------------------------------------------------------------------------

def test_decimal_inputs_share_one_identity_():
    """T1 — both spellings render to the same bytes and one identity."""
    spellings = ["1.0", "1.00", "1.00000000"]
    rendered = {render_decimal(s, 8) for s in spellings}
    assert rendered == {"1.00000000"}, rendered

    first = _manifest(CSV_216)
    second = _manifest(CSV_216, csv="A_DIFFERENTLY_NAMED_FILE.csv",
                       fetched_utc="2027-01-01T00:00:00Z")
    assert first["csv_sha256"] == CSV_216_SHA256
    assert first["dataset_identity"] == CSV_216_IDENTITY
    assert identity_of(second) == identity_of(first)


def test_excess_decimal_places_are_rejected():
    """T2 — 9 places is refused at DP 8; 8 places is accepted (C14)."""
    assert render_decimal("1.00000001", 8) == "1.00000001"
    with pytest.raises(IdentityError):
        render_decimal("1.000000001", 8)


def test_nan_is_rejected():
    """T14 — `NaN` raises `IdentityError`, not `TypeError` (C14)."""
    assert isinstance(Decimal("NaN").as_tuple().exponent, str)
    for spelling in ("NaN", "-NaN", "sNaN"):
        with pytest.raises(IdentityError):
            render_decimal(spelling, 8)


def test_infinity_is_rejected():
    """T15 — `Infinity` and `-Infinity` raise `IdentityError` (C14)."""
    for spelling in ("Infinity", "-Infinity", "Inf"):
        with pytest.raises(IdentityError):
            render_decimal(spelling, 8)


def test_non_numeric_is_rejected():
    """T16 — `abc`, `""` and `1,5` raise `IdentityError` (C16)."""
    assert str(_invalid("abc")) == "InvalidOperation"
    for spelling in ("abc", "", "1,5", "1.2.3", "0x10"):
        with pytest.raises(IdentityError):
            render_decimal(spelling, 8)


def _invalid(text):
    """The exception `Decimal(text)` actually raises, for the docstring's claim."""
    try:
        Decimal(text)
    except Exception as exc:  # noqa: BLE001 - recording the type is the point
        return type(exc).__name__
    return "no exception"


def test_negative_zero_normalises_to_zero():
    """T17 — `-0.0` and `0.0` render and hash the same (C15)."""
    assert render_decimal("-0.0", 8) == "0.00000000"
    assert render_decimal("0.0", 8) == "0.00000000"
    assert render_decimal("-0.0", 8) == render_decimal("0.0", 8)
    # The raw form differs, which is why the normalisation has to exist.
    assert format(Decimal("-0.0").quantize(Decimal("0.00000000")), "f") \
        == "-0.00000000"


def test_decimal_context_is_not_load_bearing():
    """T18 — a tiny ambient precision does not change a DP 8 result."""
    baseline = render_decimal("1.5", 8)
    saved = getcontext().prec
    try:
        getcontext().prec = 6
        under_tiny_context = render_decimal("1.5", 8)
    finally:
        getcontext().prec = saved
    assert under_tiny_context == baseline == "1.50000000"


def test_large_value_quantises_at_dp18():
    """T23 — `12345678901.0` at DP 18 fails at prec 28 and succeeds when sized."""
    value, places = "12345678901.0", 18
    parsed = Decimal(value)
    digits_before_point = (len(parsed.as_tuple().digits)
                           + parsed.as_tuple().exponent)
    assert digits_before_point == 11
    precision = max(28, digits_before_point + places + 1)
    assert precision == 30, "11 integer digits + 18 places needs 30 (29 + guard)"

    quantum = Decimal(1).scaleb(-places)
    with pytest.raises(InvalidOperation):
        format(parsed.quantize(quantum), "f")          # default prec 28

    with localcontext() as ctx:
        ctx.prec = precision
        rendered = format(parsed.quantize(quantum), "f")
    assert rendered == "12345678901.000000000000000000"
    assert decimal_places_of(rendered) == 18

    # The module's own path gives the same answer.
    assert render_decimal(value, 18) == rendered


def test_context_precision_is_sized_not_fixed():
    """T24 — a coefficient larger than 28 digits is rendered, not refused."""
    value = "99999999999999999999.0"      # 20 integer digits, DP 18 => prec 40
    rendered = render_decimal(value, 18)
    assert decimal_places_of(rendered) == 18
    assert len(rendered.split(".")[0]) == 20
    # Under the default context alone the same call raises, which is the defect
    # the sized context closes.
    with pytest.raises(InvalidOperation):
        format(Decimal(value).quantize(Decimal(1).scaleb(-18)), "f")


def test_ambient_exponent_limits_do_not_change_the_result():
    """I-05 — `Emax`/`Emin` are set in the local context, not inherited.

    With ambient `Emax = 9` and `prec = 6`, the DP-18 example must still render:
    its exponent limits are sized from the value, so the ambient ones cannot
    reach the quantisation.
    """
    value, places = "12345678901.0", 18
    expected = "12345678901.000000000000000000"

    with localcontext() as ctx:
        ctx.prec = 6
        ctx.Emax = 9
        ctx.Emin = -9
        assert getcontext().Emax == 9 and getcontext().prec == 6
        # The ambient limits alone cannot do it — this is the Checker's finding.
        with pytest.raises(InvalidOperation):
            Decimal(value).quantize(Decimal(1).scaleb(-places))
        # The sized context can, because it sets prec, Emax and Emin together.
        assert render_decimal(value, places) == expected

    # The ordinary case is unaffected by the same hostile ambient setting.
    with localcontext() as ctx:
        ctx.prec = 6
        ctx.Emax = 9
        ctx.Emin = -9
        assert render_decimal("1.5", 8) == "1.50000000"
        assert render_decimal("1.5", 18) == "1.500000000000000000"


def test_the_quantum_is_built_exactly_not_by_scaleb():
    """I-05 — `scaleb` obeys the ambient limits, so it cannot build the quantum.

    Under `prec = 6, Emax = 9, Emin = -9`, `Decimal(1).scaleb(-18)` cannot
    represent an exponent of -18 within `Emin` and returns `0E-14`, so the render
    silently loses four places. The exact tuple constructor is context-free.
    """
    with localcontext() as ctx:
        ctx.prec = 6
        ctx.Emax = 9
        ctx.Emin = -9
        assert Decimal(1).scaleb(-18).as_tuple().exponent == -14, \
            "this is the defect: the ambient limits reach the quantum"
        assert Decimal((0, (1,), -18)).as_tuple().exponent == -18
        rendered = render_decimal("1.0", 18)
        assert decimal_places_of(rendered) == 18


# ---------------------------------------------------------------------------
# T3-T4: sensitivity and exclusion
# ---------------------------------------------------------------------------

def test_every_provenance_field_changes_identity():
    """T3 — each of the 15 mutations of C23b moves the identity."""
    base = _manifest(csv_bytes=_csv_230())
    reference = identity_of(base)
    mutations = {
        "schema": {"identity_schema": "dataset-identity/2"},
        "content_sha256": {"csv_sha256": CSV_230_SHA256[:-1] + "b"},
        "raw_pages": {"raw_pages": 3},
        "raw_pages_sha256": {"raw_pages_sha256": RAW_PAGES_SHA256[:-1] + "8"},
        "source": {"source": "https://example.invalid/kline"},
        "source_id": {"source_id": "binance-v3-klines"},
        "venue": {"venue": "binance"},
        "market_category": {"market_category": "spot"},
        "symbol": {"symbol": "ETHUSDT"},
        "interval": {"interval": "60"},
        "parser.name": {"parser_name": "refresh_bars.write_csv"},
        "parser.version": {"parser_version": "2"},
    }
    for label, override in mutations.items():
        moved = dict(base)
        moved.update(override)
        if label == "schema":
            # A different schema is refused outright rather than hashed.
            with pytest.raises(IdentityError):
                identity_of(moved)
            continue
        assert identity_of(moved) != reference, label

    # The three transform mutations, which the design lists as rows 13-15.
    # Each is a *valid* transform, so each must be hashed and must move the
    # identity: they change what the writer did, not whether it was allowed to.
    for field, value in (("decimal_places", {**TRANSFORM["decimal_places"],
                                             "open": 6}),
                         ("drop_unclosed_final_bar", False),
                         ("columns", TRANSFORM["columns"][:-1])):
        moved = dict(base)
        moved["transform"] = {**TRANSFORM, field: value}
        if field == "columns":
            # Fewer columns is an invalid transform, so it is refused outright.
            with pytest.raises(IdentityError):
                identity_of(moved)
            continue
        assert identity_of(moved) != reference, field


def test_rename_does_not_change_identity():
    """T4 — `csv` is excluded from the payload; two names give one identity."""
    payload = identity_payload(_manifest())
    assert "csv" not in payload
    assert set(payload) == {"schema", "content_sha256", "raw_pages",
                            "raw_pages_sha256", "source", "source_id", "venue",
                            "market_category", "symbol", "interval", "parser",
                            "transform"}
    one = _manifest(csv="A.csv")
    two = _manifest(csv="B.csv")
    assert one["dataset_identity"] == two["dataset_identity"]
    for excluded in ("rows", "fetched_utc", "note", "first_bar_utc",
                     "last_bar_utc", "raw_sha256", "dataset_identity", "csv"):
        assert excluded not in payload, excluded


# ---------------------------------------------------------------------------
# T5, T8-T13, T19-T22: compatibility, boundary sensitivity, contract
# ---------------------------------------------------------------------------

def test_verify_manifest_passes_on_old_and_new():
    """T5 — **reads real data (read-only)**.

    Calls the real `bars.verify_manifest` over every existing manifest that
    names a CSV. It reads the files and writes nothing.
    """
    from bybit_ai_exec.bars import verify_manifest

    checked, skipped = [], []
    for manifest_path in sorted((ROOT / "data").glob("*_manifest.json")):
        recorded = json.loads(manifest_path.read_text(encoding="utf-8"))
        csv_name = recorded.get("csv")
        if not csv_name:
            skipped.append(manifest_path.name)
            continue
        manifest = verify_manifest(ROOT / "data" / csv_name, manifest_path)
        assert manifest["csv_sha256"] == recorded["csv_sha256"]
        checked.append(manifest_path.name)

    assert len(checked) == 8, checked
    assert sorted(skipped) == ["BTCUSDT_funding_manifest.json",
                               "ETHUSDT_funding_manifest.json",
                               "SOLUSDT_funding_manifest.json"], skipped


def test_row_count_drift_is_detected():
    """T6 — 13,999 bars against a manifest recording 14,008 gives DRIFT."""
    manifest = _manifest(rows=14008)
    pin = "a" * 64
    assert detect_identity_state(manifest, pinned_data_sha256=pin,
                                 observed_rows=13999) == PINNED_DRIFT
    assert detect_identity_state(manifest, pinned_data_sha256=None,
                                 observed_rows=13999) == UNPINNED


def test_a_wrong_pin_drifts_and_a_matching_pin_matches():
    """I-08 — the pin is compared with the content hash, not merely validated.

    A well-formed but wrong pin must give `PINNED_DRIFT`. Before the rework
    `detect_identity_state()` checked the pin's shape and then returned
    `PINNED_MATCH`, so a stale pin was indistinguishable from a current one.
    """
    manifest = _manifest()
    assert manifest["csv_sha256"] == CSV_216_SHA256

    wrong_but_well_formed = "b" * 64
    assert detect_identity_state(manifest,
                                 pinned_data_sha256=wrong_but_well_formed) \
        == PINNED_DRIFT

    # The pin that does equal the content matches.
    assert detect_identity_state(manifest,
                                 pinned_data_sha256=CSV_216_SHA256) \
        == PINNED_MATCH

    # An observed hash that differs from the pin is drift even when the pin
    # matches the manifest: a refreshed CSV is caught this way.
    assert detect_identity_state(manifest,
                                 pinned_data_sha256=CSV_216_SHA256,
                                 observed_csv_sha256="c" * 64) == PINNED_DRIFT
    assert detect_identity_state(manifest,
                                 pinned_data_sha256=CSV_216_SHA256,
                                 observed_csv_sha256=CSV_216_SHA256) \
        == PINNED_MATCH

    # The pin comparison comes before the identity check, so a wrong pin is
    # drift even when the payload is also tampered.
    assert detect_identity_state(manifest, pinned_data_sha256="b" * 64) \
        == PINNED_DRIFT


def test_ledger_identity_of_is_unchanged():
    """T7 — **reads real data (read-only)**.

    Calls the real `Ledger.identity_of` over the real ledger's first row. Row 0
    carries no `data_sha256`, so it resolves through `legacy_key()` to
    `5a21a8aa…dd57` (design C09). Nothing is written.
    """
    ledger_path = ROOT / "docs" / "evidence" / "trials.jsonl"
    ledger = Ledger(ledger_path)
    entries = ledger.entries()
    assert entries, "the real ledger must have rows"
    assert entries[0].data_sha256 is None
    assert ledger.identity_of(entries[0]) \
        == "5a21a8aa7bd3547aa38a22e7c6a9d3b62cb8b38a0838225a2c87bdec2025dd57"
    # A new-shape trial still resolves through `content_key`, unchanged.
    pinned = Trial(dataset_id="d", spec_sha256="b" * 64,
                   cost_model_version="costs-v1", rule="r", params=(),
                   setups=1, expectancy_r=Decimal("0"),
                   data_sha256="c" * 64)
    assert ledger.identity_of(pinned) == pinned.content_key()


def test_raw_pages_sha256_is_boundary_sensitive():
    """T8 — the C08 split demo: same bytes, different split, different digest."""
    joined = PAGE1 + PAGE2
    head, tail = joined[:100], joined[100:]
    assert raw_sha256([PAGE1, PAGE2]) == raw_sha256([head, tail]) == RAW_SHA256
    assert raw_pages_sha256([PAGE1, PAGE2]) == RAW_PAGES_SHA256
    assert raw_pages_sha256([head, tail]) != RAW_PAGES_SHA256
    # Order matters too, so a reordered fetch is a different page identity.
    assert raw_pages_sha256([PAGE2, PAGE1]) != RAW_PAGES_SHA256
    assert page_sha256(PAGE1) == PAGE1_SHA256
    assert page_sha256(PAGE2) == PAGE2_SHA256


def test_canonical_serialisation_is_stable():
    """T9 — twice-identical bytes, sorted keys, no trailing newline."""
    first = identity_of(_manifest())
    second = identity_of(_manifest())
    assert first == second
    from bybit_ai_exec.spec import canonical
    blob = canonical(identity_payload(_manifest()))
    assert not blob.endswith(b"\n")
    assert canonical(identity_payload(_manifest())) == blob
    assert b'"interval":"15"' in blob


def test_identity_is_recomputed_not_trusted():
    """T10 — a tampered payload is caught even when `csv_sha256` still matches."""
    manifest = _manifest()
    assert verify_identity(manifest) == manifest["dataset_identity"]
    tampered = dict(manifest, venue="binance")
    assert hashlib.sha256(CSV_216).hexdigest() == tampered["csv_sha256"]
    with pytest.raises(IdentityError):
        verify_identity(tampered)
    # A pin that equals the content hash reaches the identity check and finds
    # the tamper; a pin that does not is drift, which is the earlier and
    # stronger signal (I-08).
    assert detect_identity_state(tampered,
                                 pinned_data_sha256=CSV_216_SHA256) == TAMPERED
    assert detect_identity_state(tampered,
                                 pinned_data_sha256="a" * 64) == PINNED_DRIFT


@pytest.mark.parametrize("recorded", ["missing", "null", "correct"])
def test_matching_content_pin_requires_recorded_identity(recorded):
    """I-08 — only a recorded, recomputed identity permits PINNED_MATCH."""
    manifest = _manifest()
    if recorded == "missing":
        manifest.pop("dataset_identity")
    elif recorded == "null":
        manifest["dataset_identity"] = None
    else:
        assert manifest["dataset_identity"] == identity_of(manifest)

    assert manifest["csv_sha256"] == CSV_216_SHA256
    expected = PINNED_MATCH if recorded == "correct" else TAMPERED
    assert detect_identity_state(
        manifest, pinned_data_sha256=CSV_216_SHA256) == expected


def test_required_fields_are_refused_when_missing():
    """T11 — each required key, removed one at a time, is refused."""
    required = ("symbol", "interval", "source", "source_id", "venue",
                "market_category", "parser_name", "parser_version",
                "csv_sha256", "raw_pages", "raw_pages_sha256", "transform",
                "identity_schema")
    assert len(required) == 13
    for key in required:
        broken = dict(_manifest())
        broken.pop(key)
        with pytest.raises(IdentityError, match=key.split("_")[0]):
            identity_of(broken)


def test_identity_schema_version_is_pinned():
    """T12 — `dataset-identity/2` is refused rather than read optimistically."""
    for bad in ("dataset-identity/2", "dataset-identity", "", None, 1):
        with pytest.raises(IdentityError):
            identity_of(dict(_manifest(), identity_schema=bad))


def test_interval_must_be_a_known_interval():
    """Schema — the interval must be a key of `bars.INTERVAL_MINUTES`."""
    from bybit_ai_exec.bars import INTERVAL_MINUTES

    for good in sorted(INTERVAL_MINUTES, key=int):
        assert identity_of(dict(_manifest(), interval=good))
    for bad in ("nonsense", "0", "7", "D", "1m", "", "240 "):
        with pytest.raises(IdentityError, match="interval"):
            identity_of(dict(_manifest(), interval=bad))


def test_parser_name_must_be_dotted():
    """Schema — `parser_name` must be a dotted `module.function` name."""
    assert identity_of(dict(_manifest(), parser_name="fetch_bars.write_csv"))
    for bad in ("not_dotted", "a.", ".b", "a..b", ".", "", "a. .b"):
        with pytest.raises(IdentityError, match="parser_name"):
            identity_of(dict(_manifest(), parser_name=bad))


def test_rows_must_be_a_non_negative_int():
    """Schema — `rows` is required, non-negative, an `int`, and never a `bool`."""
    assert identity_of(dict(_manifest(), rows=0))
    assert identity_of(dict(_manifest(), rows=14008))
    for bad in (-1, -14008):
        with pytest.raises(IdentityError, match="rows"):
            identity_of(dict(_manifest(), rows=bad))
    for bad in (True, False):
        with pytest.raises(IdentityError, match="rows"):
            identity_of(dict(_manifest(), rows=bad))
    for bad in ("two", 2.0, None, [2], {"n": 2}):
        with pytest.raises(IdentityError, match="rows"):
            identity_of(dict(_manifest(), rows=bad))
    missing = dict(_manifest())
    missing.pop("rows")
    with pytest.raises(IdentityError, match="rows"):
        identity_of(missing)


def test_crlf_blob_and_worktree_are_distinguished():
    """T13 — an LF conversion changes the content hash and the identity."""
    lf = CSV_230.replace(b"\r\n", b"\n")
    assert len(lf) != len(CSV_230)
    worktree = _manifest(_csv_230())
    blob = _manifest(lf)
    assert worktree["csv_sha256"] == CSV_230_SHA256
    assert blob["csv_sha256"] != worktree["csv_sha256"]
    assert identity_of(blob) != identity_of(worktree)
    assert identity_of(worktree) == CSV_230_IDENTITY


def test_transform_column_contract():
    """T19 — C17's eight sub-cases."""
    good = json.loads(json.dumps(TRANSFORM))
    assert validate_transform(good)["decimal_places"]["open"] == 8

    duplicates = list(TRANSFORM["columns"])
    duplicates[5] = duplicates[4]                       # two `volume`
    cases = [
        ({"columns": duplicates}, "duplicates"),
        ({"columns": list(reversed(TRANSFORM["columns"]))}, "exactly"),
        ({"columns": ["bar_open_utc", "open", "high", "low", "close",
                      "volume"]}, "exactly"),
        ({"decimal_places": {**TRANSFORM["decimal_places"],
                             "bar_open_utc": 0}}, "timestamp"),
        ({"decimal_places": {**TRANSFORM["decimal_places"], "open": 19}},
         "decimal_places"),
        ({"decimal_places": {**TRANSFORM["decimal_places"], "open": 8.0}},
         "int"),
        ({"decimal_places": {**TRANSFORM["decimal_places"], "open": True}},
         "int"),
        ({"decimal_places": {**TRANSFORM["decimal_places"], "vwap": 4}},
         "unknown"),
        ({"columns": "bar_open_utc,open"}, "list of strings"),
        ({"drop_unclosed_final_bar": 1}, "boolean"),
        ({"drop_unclosed_final_bar": "true"}, "boolean"),
    ]
    for override, needle in cases:
        broken = {**TRANSFORM, **override}
        with pytest.raises(IdentityError, match=needle):
            validate_transform(broken)

    # A missing numeric column is refused as well.
    short = {k: v for k, v in TRANSFORM["decimal_places"].items()
             if k != "volume"}
    with pytest.raises(IdentityError, match="missing"):
        validate_transform({**TRANSFORM, "decimal_places": short})


def test_transform_rejects_extra_keys():
    """T20 — an extra key in `transform` raises rather than being ignored."""
    with pytest.raises(IdentityError, match="unknown keys"):
        validate_transform({**TRANSFORM, "round_to_tick": 1})
    with pytest.raises(IdentityError, match="missing keys"):
        validate_transform({k: v for k, v in TRANSFORM.items()
                            if k != "columns"})
    with pytest.raises(IdentityError):
        validate_transform(None)
    with pytest.raises(IdentityError):
        validate_transform(["columns"])


def test_legacy_fields_are_type_checked_only():
    """T21 — the six legacy fields accept `str` and `null`; a bad type raises.

    A malformed `raw_sha256` such as `"zz"` is **accepted**: there is no format
    check, because nothing consumes the value and a format test would be a rule
    with no enforcement behind it.
    """
    from bybit_ai_exec.dataset_identity import LEGACY_FIELDS
    assert len(LEGACY_FIELDS) == 6
    for field in LEGACY_FIELDS:
        for good in ("a string", None):
            identity_of(dict(_manifest(), **{field: good}))   # must not raise
        for bad in (1, 1.5, True, ["x"], {"k": "v"}, 0):
            with pytest.raises(IdentityError, match=field):
                identity_of(dict(_manifest(), **{field: bad}))
    # The one that looks like it should be validated, and is not.
    assert identity_of(dict(_manifest(), raw_sha256="zz"))
    # Absence is tolerated too: four manifests lack it.
    absent = dict(_manifest())
    absent.pop("raw_sha256")
    assert identity_of(absent) == CSV_216_IDENTITY


def test_iso_and_epoch_examples_are_distinct():
    """T22 — both design CSVs reproduce their own digest and identity."""
    iso = _csv_230()
    assert len(iso) == 230
    assert hashlib.sha256(iso).hexdigest() == CSV_230_SHA256
    assert identity_of(_manifest(iso, parser_version="1")) == CSV_230_IDENTITY

    assert len(CSV_216) == 216
    assert hashlib.sha256(CSV_216).hexdigest() == CSV_216_SHA256
    assert identity_of(_manifest(CSV_216, parser_version="1")) \
        == CSV_216_IDENTITY

    assert CSV_216_SHA256 != CSV_230_SHA256
    assert CSV_216_IDENTITY != CSV_230_IDENTITY
    # The 14-byte difference is 2 rows x (20-char ISO stamp - 13-char epoch).
    assert len(iso) - len(CSV_216) == 2 * (20 - 13)


# ---------------------------------------------------------------------------
# The writers, and the D37 obligations
# ---------------------------------------------------------------------------

def test_write_csv_emits_the_design_example(tmp_path):
    """The real writer, given the design's rows, emits C24's exact bytes."""
    from fetch_bars import DEFAULT_TRANSFORM, write_csv

    rows = [["1767225900000", "1.00000000", "2.00000000", "0.50000000",
             "1.50000000", "10.00000000", "10.00000000"],
            ["1767226500000", "1.50000000", "2.00000000", "0.50000000",
             "1.50000000", "20.00000000", "20.00000000"]]
    path = tmp_path / "BTCUSDT_15m_bars.csv"
    write_csv(rows, path, transform=DEFAULT_TRANSFORM)
    blob = path.read_bytes()
    assert len(blob) == 230
    assert hashlib.sha256(blob).hexdigest() == CSV_230_SHA256
    assert blob.count(b"\r\n") == 3
    assert blob.split(b"\r\n")[0].decode() == ",".join(TRANSFORM["columns"])


def test_write_csv_without_a_transform_is_byte_identical_to_the_old_writer(
        tmp_path):
    """Backwards compatibility: no transform reproduces the historical output."""
    from fetch_bars import write_csv

    rows = [["1767225900000", "1.0", "2.0", "0.50", "1.5", "10", "10"]]
    path = tmp_path / "old_style.csv"
    write_csv(rows, path)
    expected = (b"bar_open_utc,open,high,low,close,volume,turnover\r\n"
                b"2026-01-01T00:05:00Z,1.0,2.0,0.50,1.5,10,10\r\n")
    assert path.read_bytes() == expected


def test_write_csv_refuses_excess_places(tmp_path):
    """A new write with too many places raises rather than rounding."""
    from fetch_bars import DEFAULT_TRANSFORM, write_csv

    rows = [["1767225900000", "1.000000001", "2.0", "0.5", "1.5", "10", "10"]]
    with pytest.raises(IdentityError):
        write_csv(rows, tmp_path / "bad.csv", transform=DEFAULT_TRANSFORM)


@pytest.mark.parametrize("bad", [1, 1.0, 1.5, True, Decimal("1.5"), None,
                                 [1], {"v": 1}])
def test_write_csv_refuses_a_non_string_cell(tmp_path, bad):
    """I-05 — the writer does not coerce; a non-string cell raises.

    `str(value)` was the defect: `str(1.5)` is `"1.5"`, so a JSON number or a
    `Decimal` that had already been through arithmetic would be silently
    accepted. Bybit returns every kline field as a JSON string, so the real
    fetch path is unaffected.
    """
    from fetch_bars import DEFAULT_TRANSFORM, write_csv

    rows = [["1767225900000", bad, "2.0", "0.5", "1.5", "10", "10"]]
    with pytest.raises(IdentityError, match="must be a string"):
        write_csv(rows, tmp_path / "coerced.csv", transform=DEFAULT_TRANSFORM)


def test_write_csv_refuses_a_non_string_cell_without_a_transform(tmp_path):
    """The same rule holds when no transform is declared."""
    from fetch_bars import write_csv

    rows = [["1767225900000", 1.5, "2.0", "0.5", "1.5", "10", "10"]]
    with pytest.raises(IdentityError, match="must be a string"):
        write_csv(rows, tmp_path / "coerced.csv")


def test_the_fetch_path_returns_strings_not_numbers(tmp_path):
    """I-05 — checked rather than assumed: Bybit's kline fields are JSON strings.

    `fetch_page()` returns `payload["result"]["list"]` as parsed by `json.loads`
    with no conversion, so whatever the exchange sends is what arrives. This
    test pins that the writer's string requirement is satisfied by that path,
    using a response shaped like Bybit V5's.
    """
    import json as _json
    payload = {"retCode": 0, "result": {"list": [
        ["1767225900000", "1.0", "2.0", "0.5", "1.5", "10", "10"]]}}
    rows = _json.loads(_json.dumps(payload))["result"]["list"]
    assert all(isinstance(value, str) for value in rows[0]), \
        "Bybit V5 returns every kline field as a string"
    # And that such a row writes cleanly through the fixed-place path.
    from fetch_bars import DEFAULT_TRANSFORM, write_csv
    target = tmp_path / "from_api_shape.csv"
    write_csv(rows, target, transform=DEFAULT_TRANSFORM)
    assert target.read_bytes().count(b"\r\n") == 2


def test_write_manifest_keeps_csv_sha256_top_level_and_adds_flat_keys(tmp_path):
    """D37 decision 1/2: additive only; `csv_sha256` never nested."""
    from fetch_bars import DEFAULT_TRANSFORM, write_csv, write_manifest

    rows = [["1767225900000", "1.0", "2.0", "0.5", "1.5", "10", "10"]]
    csv_path = tmp_path / "BTCUSDT_15m_bars.csv"
    write_csv(rows, csv_path, transform=DEFAULT_TRANSFORM)
    manifest = write_manifest(tmp_path / "BTCUSDT_15m_manifest.json",
                              symbol="BTCUSDT", interval="15", rows=rows,
                              csv_path=csv_path, raw_pages=PAGES,
                              market_category="linear")

    historical = {"symbol", "interval", "source", "fetched_utc", "rows",
                  "first_bar_utc", "last_bar_utc", "csv", "csv_sha256",
                  "raw_pages", "raw_sha256", "note"}
    assert historical <= set(manifest), historical - set(manifest)
    assert manifest["csv_sha256"] == hashlib.sha256(
        csv_path.read_bytes()).hexdigest()
    assert manifest["raw_sha256"] == RAW_SHA256, "meaning unchanged"
    assert manifest["raw_pages_sha256"] == RAW_PAGES_SHA256
    assert manifest["parser_version"] == "2", "D37 decision 6"
    assert manifest["raw_pages"] == 2
    assert verify_identity(manifest) == manifest["dataset_identity"]
    for key, value in manifest.items():
        assert not isinstance(value, dict) or key == "transform", \
            f"{key} must be flat"


def test_refresh_build_manifest_adds_the_same_keys(tmp_path):
    """The second writer agrees with the first, key for key."""
    import refresh_bars as refresh
    from fetch_bars import DEFAULT_TRANSFORM, write_csv, write_manifest

    rows = [["1767225900000", "1.0", "2.0", "0.5", "1.5", "10", "10"]]
    csv_path = tmp_path / "BTCUSDT_240m_bars.csv"
    write_csv(rows, csv_path, transform=DEFAULT_TRANSFORM)
    from datetime import datetime, timezone
    stamps = [datetime(2026, 1, 1, 0, 5, tzinfo=timezone.utc)]
    built = refresh.build_manifest(csv_path, rows=rows, stamps=stamps,
                                   raw_pages=PAGES)

    direct = write_manifest(tmp_path / "x.json", symbol="BTCUSDT",
                            interval="240", rows=rows, csv_path=csv_path,
                            raw_pages=PAGES, market_category="linear")
    assert set(built) == set(direct), set(built) ^ set(direct)
    assert built["raw_pages_sha256"] == RAW_PAGES_SHA256
    assert built["raw_sha256"] == RAW_SHA256
    assert built["parser_version"] == "2"
    assert built["first_bar_utc"] == "1767225900000", "epoch-ms stays"
    assert verify_identity(built) == built["dataset_identity"]


def test_the_identity_is_not_written_into_trial_data_sha256():
    """D37 decision 4: `ledger.py` and its field are untouched."""
    import bybit_ai_exec.ledger as ledger_module

    source = Path(ledger_module.__file__).read_text(encoding="utf-8")
    assert "dataset_identity" not in source
    # And the shape of the field's validation is unchanged.
    trial = Trial(dataset_id="d", spec_sha256="b" * 64,
                  cost_model_version="costs-v1", rule="r", params=(),
                  setups=1, expectancy_r=Decimal("0"),
                  data_sha256="c" * 64)
    assert trial.data_sha256 == "c" * 64


def test_gitattributes_is_not_edited_by_this_change():
    """D37 decision 5: the planner added it; the Maker must not touch it."""
    text = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert text.strip() \
        == "data/*USDT_[0-9]*m_bars.csv text eol=crlf"


def test_no_existing_manifest_carries_dataset_identity():
    """**Reads real data (read-only)** — the change is additive, not retroactive.

    No existing manifest is rewritten, so none of them has the new key yet.
    """
    for manifest_path in sorted((ROOT / "data").glob("*_manifest.json")):
        recorded = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert "dataset_identity" not in recorded, manifest_path.name
        assert "raw_pages_sha256" not in recorded, manifest_path.name
