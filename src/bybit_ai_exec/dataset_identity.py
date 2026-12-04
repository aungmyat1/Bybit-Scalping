"""Dataset identity: what a bar CSV *is*, proved from its provenance.

Source: M-DATA-01A implementation (D37), binding design
`docs/evidence/M-DATA-01A_DESIGN_v4.md`. Companion module: `docs/07-reference/DATA_DICTIONARY.md`.

The problem this closes. A bar CSV already carries a content hash — `csv_sha256`
— and `bars.verify_manifest()` checks it on every session start. But a content
hash answers only one question: *are these the same bytes?* It cannot answer
"was this produced from the same source, over the same venue, by the same
parser, with the same transform, from the same raw pages?" Two files with
identical bytes derived two different ways are the same content and **not** the
same dataset, and a result computed on one is not reproducible from the other.

So the manifest carries two independent identities:

- **`csv_sha256`** — the content hash. Unchanged, top-level, still the only key
  `verify_manifest()` reads, so nothing downstream breaks.
- **`dataset_identity`** — the provenance hash, over twelve fields that describe
  how the bytes came to be. It deliberately excludes the file name, the row
  count and the fetch clock: a rename or a clock tick must not move the identity.

Three rules that are easy to get wrong and are enforced here rather than
documented:

1. **Identity is recomputed, never trusted.** `verify_identity()` hashes the
   manifest's own payload fields and compares with the recorded
   `dataset_identity`. A tampered payload is caught even when `csv_sha256` still
   matches the file, because the two hashes cover different things.
2. **Decimal places are validated, never rounded.** A value with more places
   than the transform declares is *rejected*. Rounding would silently change the
   data and make the identity depend on a rounding mode. `1.0` and `1.00` render
   to the same bytes, so one value has one canonical form and one hash.
3. **Raw page boundaries are part of the identity.** `raw_sha256` is a
   concatenation hash: the same bytes split differently give the same digest, so
   it cannot tell a re-paginated fetch from the original. `raw_pages_sha256`
   hashes the *ordered page hashes*, which sees the boundary.

T-I9 detection is included and is **detection only**: it reports `UNPINNED`,
`PINNED_MATCH`, `PINNED_DRIFT` or `TAMPERED`, and re-runs nothing, writes no
ledger row and changes no recorded value.

Pure functions. No clock, no network, no I/O. Reuses `spec.canonical()` and
`spec.digest()` by import and modifies neither.
"""
from __future__ import annotations

import hashlib
from decimal import Decimal, InvalidOperation, localcontext

from bybit_ai_exec.spec import canonical, digest

# The schema string the identity payload declares. Pinned: a manifest naming any
# other schema is refused rather than read optimistically, because a v2 payload
# could carry fields this module would silently ignore.
IDENTITY_SCHEMA = "dataset-identity/1"

# The twelve payload keys, in the order the design lists them. The order is
# documentary — `canonical()` sorts — but a reader diffing this against §3b of
# the design should not have to re-derive it.
PAYLOAD_KEYS = (
    "schema", "content_sha256", "raw_pages", "raw_pages_sha256", "source",
    "source_id", "venue", "market_category", "symbol", "interval",
    "parser", "transform",
)

# The CSV columns the transform must declare, in this exact order. Order is
# checked because column order changes the file bytes, so two orders are two
# datasets even though they hold the same fields.
TRANSFORM_COLUMNS = ("bar_open_utc", "open", "high", "low", "close", "volume",
                     "turnover")

# The timestamp column is excluded from `decimal_places`: it is rendered by the
# timestamp rule, not the decimal rule, so a place count for it would be a
# second, conflicting definition.
TIMESTAMP_COLUMN = "bar_open_utc"

# The numeric columns `decimal_places` must cover, in column order.
NUMERIC_COLUMNS = TRANSFORM_COLUMNS[1:]

# The exact key set of `transform`. Extra keys are refused, not ignored: an
# unknown key is a transform step this module would not apply while still
# hashing as if it had, so accepting one would make the identity describe a
# transform nobody performed.
TRANSFORM_KEYS = ("columns", "decimal_places", "drop_unclosed_final_bar")

# `decimal_places` is an int in 0..18 inclusive. 18 is the `Decimal` precision
# ceiling the design fixes; more would need a wider context than the sized one.
DECIMAL_PLACES_MIN = 0
DECIMAL_PLACES_MAX = 18

# The precision floor for quantisation. The context is sized to the value, with
# this as the floor, so the ordinary case runs at the familiar default.
DEFAULT_PRECISION = 28

# The exponent-limit floor. `Emax`/`Emin` are set explicitly rather than
# inherited, because an ambient `Emax=9` would make a legitimate DP-18 value
# raise for a reason that has nothing to do with the value. 999,999 is the
# `Decimal` default, so the sized context is never narrower than the usual one.
DEFAULT_EXPONENT_LIMIT = 999999

# The six manifest fields that predate the identity. One rule for all six:
# **type check only** — `str`, or `null` where an existing manifest holds null.
# No hex test, no timestamp parse, no basename test. Four of eleven existing
# manifests lack `raw_sha256` and three lack all six, so the rule has to
# tolerate absence; and none of the six is ever in the identity, so type is the
# whole of the contract.
LEGACY_FIELDS = ("first_bar_utc", "last_bar_utc", "csv", "fetched_utc", "note",
                 "raw_sha256")

# The fields the identity payload is projected from, one per payload key. Kept
# as data so a reader can see the projection rather than infer it from control
# flow.
MANIFEST_PROJECTION = (
    ("identity_schema", "schema"),
    ("csv_sha256", "content_sha256"),
    ("raw_pages", "raw_pages"),
    ("raw_pages_sha256", "raw_pages_sha256"),
    ("source", "source"),
    ("source_id", "source_id"),
    ("venue", "venue"),
    ("market_category", "market_category"),
    ("symbol", "symbol"),
    ("interval", "interval"),
)

# T-I9 verdicts. A closed vocabulary: no caller has to interpret a string.
UNPINNED = "UNPINNED"
PINNED_MATCH = "PINNED_MATCH"
PINNED_DRIFT = "PINNED_DRIFT"
TAMPERED = "TAMPERED"

_HEX = set("0123456789abcdef")


class IdentityError(ValueError):
    """A manifest, a transform or a decimal value cannot be trusted."""


# ---------------------------------------------------------------------------
# Small validators
# ---------------------------------------------------------------------------

def _require_str(payload, key):
    value = payload.get(key)
    if not isinstance(value, str) or not value:
        raise IdentityError(f"{key} must be a non-empty string")
    return value


def _require_hex64(value, key):
    if not isinstance(value, str) or len(value) != 64 \
            or any(c not in _HEX for c in value):
        raise IdentityError(f"{key} must be a 64-character lowercase hex digest")
    return value


def _require_int(payload, key, *, minimum):
    """An `int`, never a `bool`. `isinstance(True, int)` is true in Python.

    Without the bool check a manifest could write `true` for `raw_pages` and be
    accepted as 1, which is the kind of quiet coercion this module exists to
    refuse.
    """
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise IdentityError(f"{key} must be an int")
    if value < minimum:
        raise IdentityError(f"{key} must be >= {minimum}, got {value}")
    return value


def _check_legacy_fields(manifest):
    """Type check the six legacy fields. No format check, by design.

    `raw_sha256` is one of the six and gets no special case: a malformed value
    such as `"zz"` is **accepted**, because nothing reads it and a format test
    would be a rule no consumer enforces.
    """
    for key in LEGACY_FIELDS:
        if key not in manifest:
            continue
        value = manifest[key]
        if value is not None and not isinstance(value, str):
            raise IdentityError(
                f"{key} must be a string or null; type check only, "
                f"got {type(value).__name__}")


# ---------------------------------------------------------------------------
# The transform contract
# ---------------------------------------------------------------------------

def _require_dotted_name(value, key):
    """A `module.function` dotted name: at least one dot, no empty segments.

    Design §2 requires `parser_name` to be dotted, because a parser identified
    by a bare name cannot be located; `"not_dotted"` is refused.
    """
    if not isinstance(value, str) or not value:
        raise IdentityError(f"{key} must be a non-empty string")
    parts = value.split(".")
    if len(parts) < 2 or any(not p.strip() for p in parts):
        raise IdentityError(
            f"{key} must be a dotted module.function name, got {value!r}")
    return value


def _require_interval(manifest):
    """The interval must be a key of `bars.INTERVAL_MINUTES`.

    Imported lazily: `bars` imports `strategy.opening_range_fade`, so a
    module-level import here would add a package-import side effect to a module
    whose whole contract is "pure functions, no I/O".
    """
    from bybit_ai_exec.bars import INTERVAL_MINUTES
    value = manifest.get("interval")
    if not isinstance(value, str) or not value:
        raise IdentityError("interval must be a non-empty string")
    if value not in INTERVAL_MINUTES:
        raise IdentityError(
            f"interval {value!r} is not a known interval; expected one of "
            f"{sorted(INTERVAL_MINUTES, key=int)}")
    return value


def validate_transform(transform):
    """Validate a `transform` object and return its canonical dict.

    The contract, in full:

    - the key set is exactly `{columns, decimal_places, drop_unclosed_final_bar}`
      — an extra key raises rather than being ignored;
    - `columns` is a `list` of `str` equal to `TRANSFORM_COLUMNS` in order, with
      no duplicates and no missing column;
    - `decimal_places` is a `dict` keyed by the numeric columns only, each value
      an `int` in `0..18` — `bool` refused;
    - the timestamp column is absent from `decimal_places`;
    - `drop_unclosed_final_bar` is a JSON boolean — not `0`, `1` or `"true"`.
    """
    if not isinstance(transform, dict):
        raise IdentityError("transform must be an object")
    extra = sorted(set(transform) - set(TRANSFORM_KEYS))
    if extra:
        raise IdentityError(f"transform has unknown keys: {extra}")
    missing = [k for k in TRANSFORM_KEYS if k not in transform]
    if missing:
        raise IdentityError(f"transform is missing keys: {missing}")

    columns = transform["columns"]
    if not isinstance(columns, list) \
            or not all(isinstance(c, str) for c in columns):
        raise IdentityError("transform.columns must be a list of strings")
    if len(set(columns)) != len(columns):
        raise IdentityError("transform.columns has duplicates")
    if list(columns) != list(TRANSFORM_COLUMNS):
        raise IdentityError(
            f"transform.columns must be exactly {list(TRANSFORM_COLUMNS)}, "
            f"got {columns}")

    places = transform["decimal_places"]
    if not isinstance(places, dict):
        raise IdentityError("transform.decimal_places must be an object")
    if TIMESTAMP_COLUMN in places:
        raise IdentityError(
            f"transform.decimal_places must not carry {TIMESTAMP_COLUMN}: the "
            f"timestamp column is rendered by the timestamp rule")
    unknown = sorted(set(places) - set(NUMERIC_COLUMNS))
    if unknown:
        raise IdentityError(
            f"transform.decimal_places has unknown columns: {unknown}")
    absent = [c for c in NUMERIC_COLUMNS if c not in places]
    if absent:
        raise IdentityError(
            f"transform.decimal_places is missing columns: {absent}")
    for column, value in places.items():
        if isinstance(value, bool) or not isinstance(value, int):
            raise IdentityError(
                f"transform.decimal_places[{column!r}] must be an int")
        if not DECIMAL_PLACES_MIN <= value <= DECIMAL_PLACES_MAX:
            raise IdentityError(
                f"transform.decimal_places[{column!r}] must be in "
                f"{DECIMAL_PLACES_MIN}..{DECIMAL_PLACES_MAX}, got {value}")

    drop = transform["drop_unclosed_final_bar"]
    if not isinstance(drop, bool):
        raise IdentityError(
            "transform.drop_unclosed_final_bar must be a boolean")

    # Canonical copy: key order in the source must not reach the hash.
    return {
        "columns": list(columns),
        "decimal_places": {c: places[c] for c in NUMERIC_COLUMNS},
        "drop_unclosed_final_bar": drop,
    }


# ---------------------------------------------------------------------------
# Decimal rule
# ---------------------------------------------------------------------------

def _digits_before_point(value):
    """Integer digits in a finite `Decimal`'s coefficient.

    `len(digits) + exponent`, floored at 1 so `0.5` reports one digit rather
    than zero. Used to size the quantisation context.
    """
    digits, exponent = value.as_tuple().digits, value.as_tuple().exponent
    return max(1, len(digits) + exponent)


def render_decimal(value, places):
    """Render one CSV numeric value at a fixed number of decimal places.

    The order matters and is the design's:

    1. the input must be a **`str`** — a value that arrived as a JSON number has
       already lost the spelling that distinguishes `1.0` from `1.00`, so a
       number is refused rather than re-spelled;
    2. parse with `Decimal`. A non-numeric string raises `InvalidOperation`,
       mapped to `IdentityError` so the caller sees one exception type;
    3. inspect `as_tuple().exponent` **before any conversion**:
       - a `str` exponent (`'n'`, `'F'`) means NaN or infinity — rejected. This
         check must come first: comparing `Decimal("NaN")` to a number raises
         `TypeError` instead of failing closed;
       - `exponent < -places` means more places than declared — rejected, never
         rounded;
    4. `-0` is normalised to `0`, so it cannot render as `-0.00000000`;
    5. quantise inside a context **sized to the value** and render with
       `format(..., "f")`, which never uses exponent notation.

    The context sets `prec`, `Emax` and `Emin` **explicitly**. Setting only
    `prec` would leave the exponent limits ambient, so a caller with `Emax=9`
    set globally would see a legitimate DP-18 value raise for a reason that has
    nothing to do with the value. Sized limits make the result a function of the
    arguments alone.
    """
    if not isinstance(value, str):
        raise IdentityError(
            f"decimal input must be a string, got {type(value).__name__}: a "
            f"JSON number has already lost its exact spelling")
    if isinstance(places, bool) or not isinstance(places, int):
        raise IdentityError("decimal places must be an int")
    if not DECIMAL_PLACES_MIN <= places <= DECIMAL_PLACES_MAX:
        raise IdentityError(
            f"decimal places must be in {DECIMAL_PLACES_MIN}.."
            f"{DECIMAL_PLACES_MAX}, got {places}")
    try:
        parsed = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise IdentityError(f"{value!r} is not a valid decimal") from None

    exponent = parsed.as_tuple().exponent
    if not isinstance(exponent, int):
        # NaN and Infinity carry a string exponent. Checked before the range
        # test, which would raise TypeError instead of failing closed.
        raise IdentityError(f"{value!r} is not finite")
    if exponent < -places:
        raise IdentityError(
            f"{value!r} has {-exponent} decimal places, more than the "
            f"{places} the transform declares; excess places are rejected, "
            f"never rounded")

    if parsed == 0:
        parsed = abs(parsed)          # normalise -0 to 0

    # 11 integer digits plus 18 places is 29 coefficient digits; the extra
    # digit is a guard, so `prec = max(28, digits_before_point + places + 1)`.
    # A fixed 28 raises InvalidOperation for that value. Emax/Emin are set from
    # the same figure rather than inherited, so an ambient limit cannot change
    # the outcome.
    precision = max(DEFAULT_PRECISION, _digits_before_point(parsed)
                    + places + 1)
    limit = max(DEFAULT_EXPONENT_LIMIT, precision + places + 1)
    # The quantum is built from a tuple, not `Decimal(1).scaleb(-places)`:
    # `scaleb` obeys the *ambient* precision, so under a hostile `prec=6` it
    # returns `0E-14` and the render silently loses four places. The tuple
    # constructor is exact and context-free.
    quantum = Decimal((0, (1,), -places))
    with localcontext() as ctx:
        ctx.prec = precision
        ctx.Emax = limit
        ctx.Emin = -limit
        rendered = format(parsed.quantize(quantum), "f")
    if "." in rendered:
        whole, fraction = rendered.split(".")
        if len(fraction) != places:
            raise IdentityError(
                f"{value!r} rendered with {len(fraction)} places, expected "
                f"{places}")
    elif places:
        raise IdentityError(
            f"{value!r} rendered without a decimal point, expected {places} "
            f"places")
    return rendered


def decimal_places_of(value):
    """The places a rendered value actually carries. `'1.500'` -> 3.

    Used by the read-only validation path over existing files: the rule
    *measures* places, it never rewrites them.
    """
    if not isinstance(value, str):
        raise IdentityError("value must be a string")
    if "." not in value:
        return 0
    return len(value.split(".", 1)[1])


# ---------------------------------------------------------------------------
# Raw pages
# ---------------------------------------------------------------------------

def page_sha256(page):
    """SHA-256 of one raw API page, as lowercase hex.

    A `str` is encoded UTF-8 so a caller holding the response as text does not
    have to remember the encoding; `bytes` is hashed as-is.
    """
    if isinstance(page, str):
        page = page.encode("utf-8")
    if not isinstance(page, (bytes, bytearray)):
        raise IdentityError(
            f"a raw page must be bytes or str, got {type(page).__name__}")
    return hashlib.sha256(bytes(page)).hexdigest()


def raw_sha256(pages):
    """The concatenation hash — the historical `raw_sha256`, unchanged.

    **Boundary-blind on purpose, and documented as such.** Concatenating the
    pages first means the same bytes split differently hash the same, so this
    value cannot distinguish a re-paginated fetch from the original. It is kept
    because existing manifests carry it and its meaning must not shift.
    """
    return hashlib.sha256(b"".join(
        p.encode("utf-8") if isinstance(p, str) else bytes(p)
        for p in pages)).hexdigest()


def raw_pages_sha256(pages):
    """The page-identity hash: `digest` of the ordered per-page hashes.

    Hashing the hashes rather than the concatenation makes the page boundary
    part of the value, so the same bytes cut at a different offset give a
    different digest. Order is preserved, so a reordered fetch differs too.
    """
    return digest([page_sha256(page) for page in pages])


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------

def identity_payload(manifest):
    """Project a manifest onto the twelve identity fields, validated.

    The projection is the design's §3b: it reads ten top-level keys plus
    `parser_name`/`parser_version` (folded into `parser`) and `transform`. Every
    other manifest key — `csv`, `rows`, `fetched_utc`, `note`, `first_bar_utc`,
    `last_bar_utc`, `raw_sha256`, `dataset_identity` — is excluded, so renaming
    a file or re-fetching at a different minute does not move the identity.
    """
    if not isinstance(manifest, dict):
        raise IdentityError("manifest must be an object")

    schema = manifest.get("identity_schema")
    if schema != IDENTITY_SCHEMA:
        raise IdentityError(
            f"identity_schema must be {IDENTITY_SCHEMA!r}, got {schema!r}")

    symbol = _require_str(manifest, "symbol")
    if symbol != symbol.upper():
        raise IdentityError(f"symbol must be uppercase, got {symbol!r}")

    payload = {
        "schema": IDENTITY_SCHEMA,
        "content_sha256": _require_hex64(manifest.get("csv_sha256"),
                                         "csv_sha256"),
        "raw_pages": _require_int(manifest, "raw_pages", minimum=1),
        "raw_pages_sha256": _require_hex64(manifest.get("raw_pages_sha256"),
                                           "raw_pages_sha256"),
        "source": _require_str(manifest, "source"),
        "source_id": _require_str(manifest, "source_id"),
        "venue": _require_str(manifest, "venue"),
        "market_category": _require_str(manifest, "market_category"),
        "symbol": symbol,
        "interval": _require_interval(manifest),
        "parser": {
            "name": _require_dotted_name(manifest.get("parser_name"),
                                         "parser_name"),
            "version": _require_str(manifest, "parser_version"),
        },
        "transform": validate_transform(manifest.get("transform")),
    }
    # `rows` is not in the payload — a row count is content, not provenance —
    # but design §2 requires it, so it is validated here.
    _require_int(manifest, "rows", minimum=0)
    if set(payload) != set(PAYLOAD_KEYS):
        raise IdentityError("identity payload key set is wrong")
    _check_legacy_fields(manifest)
    return payload


def identity_of(manifest):
    """The dataset identity of a manifest: SHA-256 of its canonical payload."""
    return digest(identity_payload(manifest))


def verify_identity(manifest):
    """Recompute the identity and compare with the recorded one.

    Fail-closed: a mismatch means the provenance fields were edited after the
    identity was recorded, which is exactly what the recorded value exists to
    detect. Returns the identity on success.
    """
    recorded = manifest.get("dataset_identity")
    _require_hex64(recorded, "dataset_identity")
    computed = identity_of(manifest)
    if computed != recorded:
        raise IdentityError(
            f"dataset_identity mismatch: manifest records {recorded[:12]}, "
            f"recomputed {computed[:12]}. The provenance fields changed after "
            f"the identity was recorded.")
    return computed


def describe_payload(manifest):
    """Canonical payload bytes, for a diff or a cache entry."""
    return canonical(identity_payload(manifest))


# ---------------------------------------------------------------------------
# T-I9: detection only
# ---------------------------------------------------------------------------

def detect_identity_state(manifest, *, pinned_data_sha256=None,
                          observed_rows=None, observed_csv_sha256=None):
    """Classify a manifest against a pin. **Detection only.**

    The order is the design's §5d, and the order is the point: a drift that
    looks like a match must not be reported as one.

    1. `pinned_data_sha256` absent ⇒ `UNPINNED`. Nothing to compare against, so
       no claim can be made — not "match" and not "drift".
    2. `observed_rows` differs from the manifest's `rows` ⇒ `PINNED_DRIFT`.
       This is the T-I9 case: a result computed on 13,999 bars against a
       manifest recording 14,008.
    3. the **content hash is compared with the pin**. `observed_csv_sha256`
       (defaulting to the manifest's own `csv_sha256`) unequal to the pin ⇒
       `PINNED_DRIFT`. Validating the pin's shape is not comparison: a
       well-formed but wrong pin must drift, not match.
    4. recorded identity is missing, null, differs from the recomputed one,
       or `identity_of` raises `IdentityError` ⇒ `TAMPERED`.
    5. recorded identity equals the recomputed one ⇒ `PINNED_MATCH`.

    Writes nothing: no ledger row, no re-run, no change to any recorded value.
    """
    if pinned_data_sha256 is None:
        return UNPINNED
    _require_hex64(pinned_data_sha256, "pinned_data_sha256")
    if observed_rows is not None and observed_rows != manifest.get("rows"):
        return PINNED_DRIFT

    # The content comparison. `observed_csv_sha256` lets a caller pass the hash
    # of the file as it is *now*, which is how a refreshed CSV is caught; with
    # no argument the manifest's own recorded hash is used.
    actual = observed_csv_sha256
    if actual is None:
        actual = manifest.get("csv_sha256")
    if actual != pinned_data_sha256:
        return PINNED_DRIFT

    try:
        computed = identity_of(manifest)
    except IdentityError:
        return TAMPERED
    if manifest.get("dataset_identity") != computed:
        return TAMPERED
    return PINNED_MATCH
