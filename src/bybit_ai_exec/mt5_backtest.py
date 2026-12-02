"""Governed MT5 Strategy Tester procedure (T-X1, decision D25).

Modelled on the owner's mt5-1144985 ``engineering/backtest_package`` and
adapted to this repository. Offline only: nothing here launches
terminal64.exe, MetaEditor or the Strategy Tester, opens a network
connection or places an order. The owner runs the Tester; this module
prepares frozen inputs before a run and checks the evidence after it.

Pieces:
  * registry / gate file / run matrix / run segments loading;
  * gate order and per-phase permission (DEV, VAL, HOLD);
  * D0 data admission check (read-only CSV, path from config);
  * window exposure check through ``edgelab.holdout.HoldoutRegistry``;
  * frozen .ini/.set generation with sha256 and a freeze record;
  * manifest of every input hash; package validation; readiness;
  * collection of a finished run: report parsing (HTML or SpreadsheetML
    XML as MT5 exports), deal reconstruction into strategy trades and an
    exact reconciliation of net profit to the report total.

MT5 results are claims about the broker contract in the Tester, never about
Bybit perpetuals. A verdict, when computed, goes through the repo's existing
gate (``edgelab.robustness.evaluate``); nothing here re-implements a gate.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

from bybit_ai_exec.edgelab.holdout import (
    OPENED,
    SEEN,
    UNSEEN,
    HoldoutError,
    HoldoutRegistry,
)

SCHEMA_REGISTRY = "BYBIT_MT5_BACKTEST_REGISTRY_V1"
SCHEMA_GATE = "BYBIT_MT5_BACKTEST_GATE_V1"
SCHEMA_MANIFEST = "BYBIT_MT5_BACKTEST_MANIFEST_V1"
SCHEMA_FREEZE = "BYBIT_MT5_BACKTEST_FREEZE_V1"
SCHEMA_RUN = "BYBIT_MT5_RUN_EVIDENCE_V1"

# Gate order (mt5-1144985 governance guide: E0 prereg -> D0 data admission ->
# R research -> G1..G4 tester DEV -> freeze -> VAL -> G5 HOLD). A unit's
# status is one of these; its history in the gate file must be in this order.
BLOCKED = "BLOCKED"
GATE_ORDER = (
    "E0_PREREG",
    "D0_ADMITTED",
    "R_RESEARCH",
    "DEV_ALLOWED",
    "DEV_DONE",
    "FROZEN",
    "VAL_AUTHORIZED",
    "VAL_DONE",
    "HOLD_AUTHORIZED",
    "HOLD_DONE",
)
PHASES = ("DEV", "VAL", "HOLD")
PHASE_REQUIRES = {
    "DEV": "DEV_ALLOWED",
    "VAL": "VAL_AUTHORIZED",
    "HOLD": "HOLD_AUTHORIZED",
}
MODEL_REAL_TICKS = "4"  # "Every tick based on real ticks"
PLACEHOLDER = re.compile(r"TBD|TODO|PLACEHOLDER", re.I)
HEX64 = re.compile(r"^[0-9a-f]{64}$")
RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")


class Mt5BacktestError(RuntimeError):
    """Any refusal. The message names the reason."""


def sha256_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def _read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def _read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _parse_date(text) -> date:
    text = (text or "").strip()
    for fmt in ("%Y.%m.%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise Mt5BacktestError(f"not a date: {text!r}")


# --------------------------------------------------------------------------
# Package loading
# --------------------------------------------------------------------------

@dataclass
class Package:
    root: Path
    registry: dict
    gate: dict
    matrix: list
    segments: list
    config: dict

    @classmethod
    def load(cls, root):
        root = Path(root)
        cfg_path = root / "config.json"
        return cls(
            root=root,
            registry=_read_json(root / "registry.json"),
            gate=_read_json(root / "gate_status.json"),
            matrix=_read_csv(root / "run_matrix.csv"),
            segments=_read_csv(root / "run_segments.csv"),
            config=_read_json(cfg_path) if cfg_path.exists() else {},
        )

    def unit(self, unit_id):
        for u in self.registry.get("units", []):
            if u["unit_id"] == unit_id:
                return u
        raise Mt5BacktestError(f"unknown unit {unit_id}")

    def unit_status(self, unit_id):
        entry = self.gate.get("units", {}).get(unit_id)
        if entry is None:
            raise Mt5BacktestError(f"unit {unit_id} has no gate entry")
        return entry

    def segment(self, unit_id, segment_id):
        for row in self.segments:
            if row["unit_id"] == unit_id and row["segment_id"] == segment_id:
                return row
        raise Mt5BacktestError(f"unknown segment {unit_id}/{segment_id}")

    def matrix_row(self, unit_id):
        for row in self.matrix:
            if row["unit_id"] == unit_id:
                return row
        raise Mt5BacktestError(f"unit {unit_id} not in run_matrix.csv")


# --------------------------------------------------------------------------
# Gate order and permission
# --------------------------------------------------------------------------

def gate_rank(status):
    if status == BLOCKED:
        return -1
    if status not in GATE_ORDER:
        raise Mt5BacktestError(f"unknown gate status {status!r}")
    return GATE_ORDER.index(status)


def check_gate_history(entry):
    """History must start at E0_PREREG and move one step forward at a time.
    BLOCKED may appear only as the current status with no history past it."""
    status = entry.get("status")
    history = entry.get("history", [])
    if status == BLOCKED:
        if not entry.get("reason"):
            raise Mt5BacktestError("a BLOCKED unit must state its reason")
        return
    if not history:
        raise Mt5BacktestError(f"status {status} has no history")
    expected = list(GATE_ORDER[: gate_rank(status) + 1])
    got = [h.get("status") for h in history]
    if got != expected:
        raise Mt5BacktestError(f"gate order violated: history {got}, "
                               f"expected {expected}")
    for h in history:
        if not h.get("evidence"):
            raise Mt5BacktestError(f"gate {h.get('status')} has no evidence")


def check_phase_allowed(pkg: Package, unit_id, phase):
    if phase not in PHASES:
        raise Mt5BacktestError(f"unknown phase {phase}")
    entry = pkg.unit_status(unit_id)
    check_gate_history(entry)
    status = entry["status"]
    if status == BLOCKED:
        raise Mt5BacktestError(f"unit {unit_id} is BLOCKED: {entry['reason']}")
    need = PHASE_REQUIRES[phase]
    if phase == "DEV":
        ok = gate_rank("DEV_ALLOWED") <= gate_rank(status) < gate_rank("FROZEN")
    else:
        ok = status == need
    if not ok:
        raise Mt5BacktestError(f"{phase} needs gate {need}; unit {unit_id} "
                               f"is {status}")
    if phase in ("VAL", "HOLD"):
        auth = entry.get("authorization_id")
        if not auth or PLACEHOLDER.search(str(auth)):
            raise Mt5BacktestError(f"{phase} needs an owner authorization_id")


# --------------------------------------------------------------------------
# D0 data admission (read-only)
# --------------------------------------------------------------------------

def check_data_admitted(pkg: Package, unit):
    path = pkg.config.get("data_admission_csv")
    if not path:
        raise Mt5BacktestError("config.json has no data_admission_csv")
    path = Path(path)
    if not path.is_file():
        raise Mt5BacktestError(f"data admission file not found: {path}")
    source = unit.get("data_source_id")
    if not source:
        raise Mt5BacktestError(f"unit {unit['unit_id']} names no data source")
    for row in _read_csv(path):
        if row.get("source_id") == source:
            verdict = (row.get("owner_verdict") or "").strip().upper()
            if verdict != "ADMIT":
                raise Mt5BacktestError(f"data source {source} is not admitted "
                                       f"(owner_verdict={verdict or 'none'})")
            return row
    raise Mt5BacktestError(f"data source {source} not in {path.name}; "
                           f"treated as D0-rejected")


# --------------------------------------------------------------------------
# Window exposure (reuses edgelab.holdout)
# --------------------------------------------------------------------------

def window_id(unit_id, segment):
    return (f"MT5:{unit_id}:{segment['segment_id']}:"
            f"{segment['from_date']}..{segment['to_date']}")


def _overlaps(a, b):
    return a[0] <= b[1] and b[0] <= a[1]


def check_segments(pkg: Package):
    """Per unit: DEV, VAL and HOLD windows must not overlap and must be in
    time order DEV < VAL < HOLD. A HOLD window is the last one."""
    by_unit = {}
    for row in pkg.segments:
        if row["phase"] not in PHASES:
            raise Mt5BacktestError(f"segment {row['segment_id']}: bad phase")
        span = (_parse_date(row["from_date"]), _parse_date(row["to_date"]))
        if span[0] > span[1]:
            raise Mt5BacktestError(f"segment {row['segment_id']}: from > to")
        by_unit.setdefault(row["unit_id"], []).append((row, span))
    for unit_id, rows in by_unit.items():
        for i, (ra, sa) in enumerate(rows):
            for rb, sb in rows[i + 1:]:
                if _overlaps(sa, sb):
                    raise Mt5BacktestError(
                        f"{unit_id}: windows {ra['segment_id']} and "
                        f"{rb['segment_id']} overlap")
        for ra, sa in rows:
            for rb, sb in rows:
                if PHASES.index(ra["phase"]) < PHASES.index(rb["phase"]) \
                        and not sa[1] < sb[0]:
                    raise Mt5BacktestError(
                        f"{unit_id}: {ra['phase']} window {ra['segment_id']} "
                        f"must end before {rb['phase']} {rb['segment_id']}")


def check_exposure(pkg: Package, unit_id, segment, holdout: HoldoutRegistry):
    """VAL and HOLD windows must be UNSEEN in the holdout registry, and must
    not overlap any window the registry records as SEEN or OPENED for this
    unit. DEV windows are research and need no fresh window."""
    if segment["phase"] == "DEV":
        return
    wid = window_id(unit_id, segment)
    try:
        state = holdout.status(wid)
    except HoldoutError:
        raise Mt5BacktestError(f"window {wid} not registered in the holdout "
                               f"registry; register it UNSEEN first")
    if state != UNSEEN:
        raise Mt5BacktestError(f"window {wid} is {state}; it was already used "
                               f"and is not unseen")
    span = (_parse_date(segment["from_date"]), _parse_date(segment["to_date"]))
    prefix = f"MT5:{unit_id}:"
    for ev in holdout.events():
        other = ev["window_id"]
        if other == wid or not other.startswith(prefix):
            continue
        if holdout.status(other) not in (SEEN, OPENED):
            continue
        a, b = other.rsplit(":", 1)[1].split("..")
        if _overlaps(span, (_parse_date(a), _parse_date(b))):
            raise Mt5BacktestError(f"window {wid} overlaps used window {other}")
    # Calendar protected periods from the registry also apply.
    for p in pkg.registry.get("protected_periods", []):
        pspan = (_parse_date(p["from"]), _parse_date(p["to"]))
        if _overlaps(span, pspan) and p.get("phase_allowed") != segment["phase"]:
            raise Mt5BacktestError(f"window {wid} touches protected period "
                                   f"{p['from']}..{p['to']}: {p['reason']}")


def open_window(pkg, unit_id, segment, holdout, *, spec_sha256, opener):
    """Record that a VAL/HOLD window is now read. Second open is refused by
    HoldoutRegistry itself."""
    check_exposure(pkg, unit_id, segment, holdout)
    return holdout.open(window_id(unit_id, segment), spec_sha256=spec_sha256,
                        opener=opener)


# --------------------------------------------------------------------------
# Frozen .set / .ini generation
# --------------------------------------------------------------------------

def render_set(parameters: dict) -> str:
    """MT5 .set format, one input per line, optimisation flag N on every line
    (a frozen run optimises nothing)."""
    lines = []
    for name in sorted(parameters):
        value = str(parameters[name])
        if PLACEHOLDER.search(value) or value == "":
            raise Mt5BacktestError(f"input {name} is not frozen: {value!r}")
        lines.append(f"{name}={value}||{value}||0||{value}||N")
    return "\r\n".join(lines) + "\r\n"


def parse_set(text: str) -> dict:
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(";"):
            continue
        name, _, rest = line.partition("=")
        parts = rest.split("||")
        if len(parts) >= 5 and parts[4].strip().upper() == "Y":
            raise Mt5BacktestError(f"input {name} is set to optimise; not frozen")
        out[name.strip()] = parts[0].strip()
    return out


def render_ini(unit, row, segment, set_name, report_name) -> str:
    tester = [
        ("Expert", unit["ea_path"]),
        ("ExpertParameters", set_name),
        ("Symbol", unit["symbol"]),
        ("Period", unit["timeframe"]),
        ("Model", row["model"]),
        ("Optimization", "0"),
        ("ForwardMode", "0"),
        ("Visual", "0"),
        ("FromDate", segment["from_date"]),
        ("ToDate", segment["to_date"]),
        ("Deposit", row["deposit"]),
        ("Currency", row["currency"]),
        ("Leverage", row["leverage"]),
        ("ExecutionMode", row["execution_delay_ms"]),
        ("Report", report_name),
        ("ReplaceReport", "0"),
        ("ShutdownTerminal", "1"),
    ]
    return "[Tester]\r\n" + "".join(f"{k}={v}\r\n" for k, v in tester)


def check_unit_frozen(unit, row):
    for key in ("ea_path", "ea_sha256", "symbol", "timeframe"):
        val = str(unit.get(key) or "")
        if not val or PLACEHOLDER.search(val):
            raise Mt5BacktestError(f"unit {unit['unit_id']}: {key} not frozen")
    if not HEX64.match(unit["ea_sha256"]):
        raise Mt5BacktestError("ea_sha256 must be a 64-hex digest")
    if row.get("model") != MODEL_REAL_TICKS:
        raise Mt5BacktestError("model must be 4 (every tick based on real ticks)")
    for key in ("deposit", "currency", "leverage", "execution_delay_ms"):
        if not row.get(key) or PLACEHOLDER.search(row[key]):
            raise Mt5BacktestError(f"run_matrix {key} not frozen")
    params = unit.get("parameters")
    if not isinstance(params, dict) or not params:
        raise Mt5BacktestError(f"unit {unit['unit_id']}: no frozen parameters")


def generate(pkg: Package, unit_id, segment_id, *, holdout=None,
             ea_file=None):
    """Write ini/<unit>_<seg>.ini and sets/<unit>_<seg>.set plus a freeze
    record. Refuses unless the unit is allowed for the segment's phase, the
    data is admitted, every input is frozen, and (VAL/HOLD) the window is
    unseen. Refuses to overwrite an existing freeze record."""
    unit = pkg.unit(unit_id)
    row = pkg.matrix_row(unit_id)
    seg = pkg.segment(unit_id, segment_id)
    check_phase_allowed(pkg, unit_id, seg["phase"])
    check_data_admitted(pkg, unit)
    check_unit_frozen(unit, row)
    check_edgelab_exposure(pkg, unit, seg)
    if ea_file is not None and sha256_file(ea_file) != unit["ea_sha256"]:
        raise Mt5BacktestError("EA file hash differs from registry ea_sha256")
    if seg["phase"] != "DEV":
        if holdout is None:
            raise Mt5BacktestError(f"{seg['phase']} needs the holdout registry")
        check_exposure(pkg, unit_id, seg, holdout)
    stem = f"{unit_id}_{segment_id}"
    freeze_path = pkg.root / "frozen" / f"{stem}.json"
    if freeze_path.exists():
        raise Mt5BacktestError(f"{freeze_path.name} exists; frozen inputs are "
                               f"never regenerated")
    set_text = render_set(unit["parameters"])
    ini_text = render_ini(unit, row, seg, f"{stem}.set", f"RUN_{stem}")
    for sub, name, text in (("sets", f"{stem}.set", set_text),
                            ("ini", f"{stem}.ini", ini_text)):
        (pkg.root / sub).mkdir(parents=True, exist_ok=True)
        (pkg.root / sub / name).write_bytes(text.encode("utf-8"))
    record = {
        "schema": SCHEMA_FREEZE,
        "unit_id": unit_id,
        "segment_id": segment_id,
        "phase": seg["phase"],
        "window_id": window_id(unit_id, seg),
        "ea_path": unit["ea_path"],
        "ea_sha256": unit["ea_sha256"],
        "parameters": unit["parameters"],
        "set_file": f"sets/{stem}.set",
        "set_sha256": sha256_bytes(set_text.encode("utf-8")),
        "ini_file": f"ini/{stem}.ini",
        "ini_sha256": sha256_bytes(ini_text.encode("utf-8")),
    }
    record["freeze_sha256"] = sha256_bytes(_canon(record))
    freeze_path.parent.mkdir(parents=True, exist_ok=True)
    freeze_path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    return record


# --------------------------------------------------------------------------
# Manifest and validation
# --------------------------------------------------------------------------

MANIFEST_INPUTS = ("registry.json", "gate_status.json", "run_matrix.csv",
                   "run_segments.csv", "config.json",
                   "edgelab_exposure.json")


def _package_files(root: Path):
    files = [n for n in MANIFEST_INPUTS if (root / n).exists()]
    for sub in ("ini", "sets", "frozen"):
        d = root / sub
        if d.is_dir():
            files += sorted(f"{sub}/{p.name}" for p in d.iterdir() if p.is_file())
    return files


def build_manifest(pkg: Package):
    files = {name: sha256_file(pkg.root / name) for name in _package_files(pkg.root)}
    manifest = {"schema": SCHEMA_MANIFEST, "files": files}
    manifest["manifest_sha256"] = sha256_bytes(_canon(files))
    (pkg.root / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def validate(pkg: Package):
    """Returns a list of problems (empty means valid)."""
    problems = []

    def guard(fn, *a):
        try:
            fn(*a)
        except (Mt5BacktestError, HoldoutError, KeyError, ValueError) as exc:
            problems.append(str(exc))

    if pkg.registry.get("schema") != SCHEMA_REGISTRY:
        problems.append("registry schema mismatch")
    if pkg.gate.get("schema") != SCHEMA_GATE:
        problems.append("gate_status schema mismatch")
    reg_ids = {u["unit_id"] for u in pkg.registry.get("units", [])}
    gate_ids = set(pkg.gate.get("units", {}))
    mat_ids = {r["unit_id"] for r in pkg.matrix}
    if not (reg_ids == gate_ids == mat_ids):
        problems.append(f"unit sets differ: registry {sorted(reg_ids)}, gate "
                        f"{sorted(gate_ids)}, matrix {sorted(mat_ids)}")
    for uid in gate_ids:
        guard(check_gate_history, pkg.gate["units"][uid])
    if pkg.gate.get("mt5_launch_allowed") is not False:
        problems.append("gate_status must keep mt5_launch_allowed false; the "
                        "owner launches the Tester by hand")
    guard(check_segments, pkg)
    for row in pkg.segments:
        if row["unit_id"] not in reg_ids:
            problems.append(f"segment {row['segment_id']} names unknown unit")
    # No edits after freeze.
    frozen = pkg.root / "frozen"
    if frozen.is_dir():
        for path in sorted(frozen.glob("*.json")):
            rec = _read_json(path)
            body = {k: v for k, v in rec.items() if k != "freeze_sha256"}
            if sha256_bytes(_canon(body)) != rec.get("freeze_sha256"):
                problems.append(f"{path.name}: freeze record edited")
            for key in ("set", "ini"):
                f = pkg.root / rec[f"{key}_file"]
                if not f.exists() or sha256_file(f) != rec[f"{key}_sha256"]:
                    problems.append(f"{rec[f'{key}_file']} edited after freeze")
            try:
                unit = pkg.unit(rec["unit_id"])
                if unit.get("ea_sha256") != rec["ea_sha256"] or \
                        unit.get("parameters") != rec["parameters"]:
                    problems.append(f"{path.name}: registry changed after freeze")
            except Mt5BacktestError as exc:
                problems.append(str(exc))
    # Manifest must match current files.
    mpath = pkg.root / "manifest.json"
    if mpath.exists():
        manifest = _read_json(mpath)
        current = {n: sha256_file(pkg.root / n) for n in _package_files(pkg.root)}
        if manifest.get("files") != current:
            changed = sorted(set(current.items()) ^ set(manifest.get("files", {}).items()))
            problems.append(f"manifest stale: {sorted({c[0] for c in changed})}")
    else:
        problems.append("manifest.json missing; run build-manifest")
    return problems


def readiness(pkg: Package, unit_id, segment_id, *, holdout=None):
    """Per-check readiness for one segment. Never launches anything."""
    checks = []

    def step(name, fn, *a, **kw):
        try:
            fn(*a, **kw)
            checks.append((name, "OK", ""))
        except (Mt5BacktestError, HoldoutError, KeyError, ValueError) as exc:
            checks.append((name, "BLOCKED", str(exc)))

    unit = None
    try:
        unit = pkg.unit(unit_id)
        seg = pkg.segment(unit_id, segment_id)
    except Mt5BacktestError as exc:
        return {"ready": False, "checks": [("unit/segment", "BLOCKED", str(exc))]}
    problems = validate(pkg)
    checks.append(("package valid", "OK" if not problems else "BLOCKED",
                   "; ".join(problems)))
    step("gate allows phase", check_phase_allowed, pkg, unit_id, seg["phase"])
    step("D0 data admitted", check_data_admitted, pkg, unit)
    step("inputs frozen", check_unit_frozen, unit, pkg.matrix_row(unit_id))
    step("EdgeLab ledger exposure", check_edgelab_exposure, pkg, unit, seg)
    if seg["phase"] != "DEV":
        if holdout is None:
            checks.append(("window unseen", "BLOCKED", "no holdout registry"))
        else:
            step("window unseen", check_exposure, pkg, unit_id, seg, holdout)
    fz = pkg.root / "frozen" / f"{unit_id}_{segment_id}.json"
    checks.append(("freeze record", "OK" if fz.exists() else "BLOCKED",
                   "" if fz.exists() else "run generate first"))
    return {"ready": all(c[1] == "OK" for c in checks), "checks": checks}


# --------------------------------------------------------------------------
# Report parsing
# --------------------------------------------------------------------------

def to_decimal(text) -> Decimal:
    raw = str(text or "").replace(" ", "").replace(" ", "").strip()
    if raw in ("", "-"):
        return Decimal("0")
    try:
        return Decimal(raw)
    except InvalidOperation:
        raise Mt5BacktestError(f"not a number: {text!r}")


class _TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self._row, self._cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _decode(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    if raw[:3] == b"\xef\xbb\xbf":
        return raw[3:].decode("utf-8")
    return raw.decode("utf-8")


def _xml_rows(text):
    root = ElementTree.fromstring(text)
    rows = []
    for el in root.iter():
        if el.tag.split("}")[-1] == "Row":
            cells = []
            for c in el:
                if c.tag.split("}")[-1] == "Cell":
                    cells.append(" ".join("".join(c.itertext()).split()))
            rows.append(cells)
    return rows


DEAL_COLUMNS = ("Time", "Deal", "Symbol", "Type", "Direction", "Volume",
                "Price", "Order", "Commission", "Swap", "Profit", "Balance",
                "Comment")
HEADER_LABELS = {
    "expert": "Expert", "symbol": "Symbol", "period": "Period",
    "parameters": "Inputs", "company": "Company", "server": "Server",
    "build": "Build", "currency": "Currency", "initial_deposit": "Initial Deposit",
    "leverage": "Leverage", "total_net_profit": "Total Net Profit",
    "gross_profit": "Gross Profit", "gross_loss": "Gross Loss",
    "total_deals": "Total Deals", "history_quality": "History Quality",
}


def parse_report(path):
    """Parse an MT5 Strategy Tester report (.html as saved by the Tester, or
    .xml SpreadsheetML). Returns {"header": {...}, "inputs": {...},
    "deals": [...]}. Label cells end with ':' and the value is the next
    non-empty cell; the deals table starts at the row whose cells equal
    DEAL_COLUMNS."""
    raw = Path(path).read_bytes()
    text = _decode(raw)
    if Path(path).suffix.lower() == ".xml" or text.lstrip().startswith("<?xml"):
        rows = _xml_rows(text)
    else:
        p = _TableParser()
        p.feed(text)
        rows = p.rows
    header, inputs, deals = {}, {}, []
    in_deals = in_inputs = False
    for cells in rows:
        nonempty = [c for c in cells if c != ""]
        if tuple(nonempty) == DEAL_COLUMNS:
            in_deals, in_inputs = True, False
            continue
        if in_deals:
            if len(cells) >= len(DEAL_COLUMNS) and cells[0]:
                deals.append(dict(zip(DEAL_COLUMNS, cells[:len(DEAL_COLUMNS)])))
            continue
        labels = [c for c in nonempty if c.endswith(":")]
        if labels and labels[0] != "Inputs:":
            in_inputs = False
        if nonempty[:1] == ["Inputs:"]:
            in_inputs = True
            nonempty = nonempty[1:]
            labels = labels[1:]
        if in_inputs and len(nonempty) == 1 and "=" in nonempty[0] and not labels:
            k, _, v = nonempty[0].partition("=")
            inputs[k.strip()] = v.strip()
            continue
        for i, c in enumerate(cells):
            if c.endswith(":") and c != "Inputs:":
                value = next((v for v in cells[i + 1:] if v != ""), "")
                header.setdefault(c[:-1].strip(), value)
    hdr = {key: header.get(label, "") for key, label in HEADER_LABELS.items()}
    return {"header": hdr, "inputs": inputs, "deals": deals}


# --------------------------------------------------------------------------
# Deals -> strategy trades, and reconciliation
# --------------------------------------------------------------------------

@dataclass
class Trade:
    symbol: str
    side: str
    open_time: str
    close_time: str = ""
    deals: list = field(default_factory=list)
    volume_in: Decimal = Decimal("0")
    profit: Decimal = Decimal("0")
    commission: Decimal = Decimal("0")
    swap: Decimal = Decimal("0")

    @property
    def net(self):
        return self.profit + self.commission + self.swap

    def as_dict(self):
        return {
            "symbol": self.symbol, "side": self.side,
            "open_time": self.open_time, "close_time": self.close_time,
            "deals": self.deals, "volume": str(self.volume_in),
            "partial_closes": sum(1 for d in self.deals if d["direction"] != "in") - 1,
            "profit": str(self.profit), "commission": str(self.commission),
            "swap": str(self.swap), "net": str(self.net),
        }


def reconstruct_trades(deals):
    """Group deals into strategy trades by netting per symbol: a trade opens
    when the net position leaves zero and closes when it returns to zero, so
    partial closes (several 'out' deals) belong to one trade. 'in/out'
    (reversal) closes the trade and opens the opposite one with the rest.
    Returns (trades, open_trades, other_deals)."""
    trades, open_by_symbol, other = [], {}, []
    pos = {}
    for d in deals:
        typ = d["Type"].lower()
        if typ not in ("buy", "sell"):
            other.append(d)  # balance, credit, correction
            continue
        sym, direction = d["Symbol"], d["Direction"].lower()
        vol = to_decimal(d["Volume"])
        signed = vol if typ == "buy" else -vol
        cur = pos.get(sym, Decimal("0"))
        rec = {"deal": d["Deal"], "time": d["Time"], "type": typ,
               "direction": direction, "volume": str(vol)}
        t = open_by_symbol.get(sym)
        if direction == "in":
            if cur != 0 and (cur > 0) != (signed > 0):
                raise Mt5BacktestError(f"deal {d['Deal']}: 'in' against an "
                                       f"open position (hedging account?)")
            if t is None:
                t = Trade(sym, "long" if signed > 0 else "short", d["Time"])
                open_by_symbol[sym] = t
            t.volume_in += vol
        elif direction in ("out", "in/out", "out by"):
            if t is None:
                raise Mt5BacktestError(f"deal {d['Deal']}: close with no open trade")
        else:
            raise Mt5BacktestError(f"deal {d['Deal']}: unknown direction {direction}")
        t.deals.append(rec)
        t.profit += to_decimal(d["Profit"])
        t.commission += to_decimal(d["Commission"])
        t.swap += to_decimal(d["Swap"])
        new = cur + signed
        pos[sym] = new
        if direction != "in" and (new == 0 or (cur > 0) != (new > 0)):
            t.close_time = d["Time"]
            trades.append(t)
            del open_by_symbol[sym]
            if new != 0:  # reversal remainder opens the opposite trade
                if direction != "in/out":
                    raise Mt5BacktestError(f"deal {d['Deal']}: over-close")
                nt = Trade(sym, "long" if new > 0 else "short", d["Time"])
                nt.volume_in = abs(new)
                open_by_symbol[sym] = nt
    return trades, list(open_by_symbol.values()), other


def reconcile(report):
    """Sum of profit + commission + swap over every trading deal must equal
    the report's Total Net Profit exactly (Decimal, to the cent as printed).
    Any difference, an unparsable total, or a position left open refuses."""
    total_txt = report["header"].get("total_net_profit", "")
    if not total_txt:
        raise Mt5BacktestError("report has no Total Net Profit")
    total = to_decimal(total_txt)
    trades, still_open, _ = reconstruct_trades(report["deals"])
    if still_open:
        raise Mt5BacktestError(f"{len(still_open)} position(s) still open at "
                               f"report end; refusing (no mark-to-market)")
    deal_sum = sum((to_decimal(d["Profit"]) + to_decimal(d["Commission"]) +
                    to_decimal(d["Swap"]) for d in report["deals"]
                    if d["Type"].lower() in ("buy", "sell")), Decimal("0"))
    trade_sum = sum((t.net for t in trades), Decimal("0"))
    if deal_sum != total or trade_sum != total:
        raise Mt5BacktestError(f"net profit does not reconcile: report "
                               f"{total}, deals {deal_sum}, trades {trade_sum}")
    declared = report["header"].get("total_deals")
    if declared:
        n = sum(1 for d in report["deals"] if d["Type"].lower() in ("buy", "sell"))
        # MT5 'Total Deals' counts trading deals only.
        if int(to_decimal(declared)) != n:
            raise Mt5BacktestError(f"Total Deals {declared} != {n} parsed deals")
    return trades, total


# --------------------------------------------------------------------------
# Collect a finished run
# --------------------------------------------------------------------------

def collect_run(pkg: Package, run_id, unit_id, segment_id, *, report_path,
                ea_file, holdout=None, opener="owner"):
    """Turn one finished, owner-run Tester report into a versioned evidence
    record under evidence/runs/<run_id>/. Refuses on any identity mismatch
    (EA hash, symbol, period, parameters, dates via freeze record), on a
    non-reconciling total, or if the run folder exists. For VAL/HOLD the
    window is opened in the holdout registry (second use refused)."""
    if not RUN_ID.match(run_id):
        raise Mt5BacktestError("invalid run_id")
    out = pkg.root / "evidence" / "runs" / run_id
    if out.exists():
        raise Mt5BacktestError(f"run folder exists: {run_id}; never overwritten")
    fz_path = pkg.root / "frozen" / f"{unit_id}_{segment_id}.json"
    if not fz_path.exists():
        raise Mt5BacktestError("no freeze record; inputs were never frozen")
    problems = validate(pkg)
    if problems:
        raise Mt5BacktestError("package invalid: " + "; ".join(problems))
    freeze = _read_json(fz_path)
    unit = pkg.unit(unit_id)
    seg = pkg.segment(unit_id, segment_id)
    check_phase_allowed(pkg, unit_id, seg["phase"])
    ea_hash = sha256_file(ea_file)
    if ea_hash != freeze["ea_sha256"]:
        raise Mt5BacktestError("EA hash differs from the frozen ea_sha256")
    report = parse_report(report_path)
    hdr = report["header"]
    mism = []
    if hdr["symbol"] and hdr["symbol"].casefold() != unit["symbol"].casefold():
        mism.append(f"symbol {hdr['symbol']} != {unit['symbol']}")
    if not hdr["symbol"]:
        mism.append("report has no Symbol")
    if unit["timeframe"].casefold() not in hdr["period"].casefold():
        mism.append(f"period {hdr['period']!r} lacks {unit['timeframe']}")
    want_dates = f"{seg['from_date']} - {seg['to_date']}"
    if want_dates not in hdr["period"]:
        mism.append(f"period {hdr['period']!r} lacks dates {want_dates}")
    expert = Path(unit["ea_path"].replace("\\", "/")).stem
    if hdr["expert"] and expert.casefold() not in hdr["expert"].casefold():
        mism.append(f"expert {hdr['expert']} != {expert}")
    frozen_params = {k: str(v) for k, v in freeze["parameters"].items()}
    if report["inputs"] != frozen_params:
        mism.append(f"inputs differ from freeze: report {report['inputs']}, "
                    f"frozen {frozen_params}")
    if mism:
        raise Mt5BacktestError("run identity mismatch: " + "; ".join(mism))
    trades, total = reconcile(report)
    if seg["phase"] != "DEV":
        if holdout is None:
            raise Mt5BacktestError(f"{seg['phase']} needs the holdout registry")
        open_window(pkg, unit_id, seg, holdout,
                    spec_sha256=freeze["freeze_sha256"], opener=opener)
    record = {
        "schema": SCHEMA_RUN,
        "claim_scope": "MT5 broker contract in the Strategy Tester only; not "
                       "a Bybit claim",
        "run_id": run_id, "unit_id": unit_id, "segment_id": segment_id,
        "phase": seg["phase"], "window_id": window_id(unit_id, seg),
        "strategy": unit["strategy"], "ea_path": unit["ea_path"],
        "ea_sha256": ea_hash, "freeze_sha256": freeze["freeze_sha256"],
        "parameters": frozen_params,
        "terminal_build": hdr["build"], "broker": hdr["company"],
        "server": hdr["server"], "symbol": hdr["symbol"],
        "period": hdr["period"], "from_date": seg["from_date"],
        "to_date": seg["to_date"],
        "server_utc_offset_hours": seg.get("server_utc_offset") or None,
        "currency": hdr["currency"],
        "initial_deposit": hdr["initial_deposit"],
        "history_quality": hdr["history_quality"],
        "report_sha256": sha256_file(report_path),
        "total_net_profit": str(total),
        "commission_total": str(sum((t.commission for t in trades), Decimal("0"))),
        "swap_total": str(sum((t.swap for t in trades), Decimal("0"))),
        "deals": report["deals"],
        "trades": [t.as_dict() for t in trades],
        "reconciled": True,
    }
    out.mkdir(parents=True)
    body = json.dumps(record, indent=2, sort_keys=True) + "\n"
    (out / "run.json").write_text(body, encoding="utf-8")
    (out / Path(report_path).name).write_bytes(Path(report_path).read_bytes())
    (out / "MANIFEST.sha256").write_text(
        "".join(f"{sha256_file(p)}  {p.name}\n" for p in sorted(out.iterdir())),
        encoding="utf-8")
    return record


# --------------------------------------------------------------------------
# EdgeLab evidence contract mapping (ag-edgelab verification/evidence.py)
# --------------------------------------------------------------------------

EDGELAB_MAPPING_VERSION = "MT5_RUN_TO_EDGELAB_TRADEOUTCOME_V1"
# EdgeLab TradeOutcome field -> MT5 source. Required fields have no default
# in EdgeLab; an unmapped required field refuses the mapping.
EDGELAB_FIELD_MAP = {
    "trade_id": ("required", "run_id + ':' + trade index"),
    "executed_at": ("required", "trade open_time (MT5 server time) minus "
                    "registry server_utc_offset_hours -> UTC"),
    "r": ("required", "trade net (profit + commission + swap, signed cash) / "
          "owner-given money_per_r"),
    "regime": ("required", "owner-supplied regime classifier; MT5 has none"),
    "market_state_sha256": ("required", "owner-supplied sha256 of the market "
                            "state record per trade; MT5 has none (EdgeLab "
                            "production classification uses it)"),
    "gross_r": ("optional", "trade profit / money_per_r"),
    "spread_cost_r": ("optional", "None: MT5 embeds spread in deal price"),
    "commission_cost_r": ("optional", "None: MT5 commission is a signed cash "
                          "flow (credits allowed) kept in r; EdgeLab requires "
                          ">= 0, so it is not forced into this field"),
    "slippage_cost_r": ("optional", "None: Tester slippage is modelled, not "
                        "measured"),
    "funding_cost_r": ("optional", "None: MT5 swap is a signed cash flow kept "
                       "in r"),
}
COST_LABEL = ("MODEL: historical Strategy Tester costs (symbol spec spread, "
              "commission, swap as configured in the terminal). Not measured "
              "VT Markets friction; see ag-edgelab "
              "scripts/capture_vtmarkets_friction.py")


def to_edgelab_trades(record, *, money_per_r, regime_of=None,
                      server_utc_offset_hours=None, market_state_of=None):
    """Map a collected run onto EdgeLab TradeOutcome dicts (version
    EDGELAB_MAPPING_VERSION). Refuses when a required field has no source."""
    from datetime import timedelta

    missing = []
    if money_per_r is None:
        missing.append("r (money_per_r not given)")
    if regime_of is None:
        missing.append("regime (no classifier)")
    if market_state_of is None:
        missing.append("market_state_sha256 (no market state source)")
    if server_utc_offset_hours is None:
        missing.append("executed_at (server_utc_offset_hours unknown)")
    if missing:
        raise Mt5BacktestError("unmapped required EdgeLab fields: " +
                               ", ".join(missing))
    r_unit = Decimal(str(money_per_r))
    if r_unit <= 0:
        raise Mt5BacktestError("money_per_r must be positive and owner-given")
    out = []
    for i, t in enumerate(record["trades"]):
        local = datetime.strptime(t["open_time"], "%Y.%m.%d %H:%M:%S")
        utc = local - timedelta(hours=float(server_utc_offset_hours))
        out.append({
            "trade_id": f"{record['run_id']}:{i}",
            "executed_at": utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "r": float(Decimal(t["net"]) / r_unit),
            "regime": regime_of(t),
            "market_state_sha256": _hex64(market_state_of(t)),
            "gross_r": float(Decimal(t["profit"]) / r_unit),
            "spread_cost_r": None, "commission_cost_r": None,
            "slippage_cost_r": None, "funding_cost_r": None,
        })
    return out


def _hex64(value):
    if not isinstance(value, str) or not HEX64.match(value):
        raise Mt5BacktestError("market_state_sha256 must be a 64-hex digest")
    return value


# EdgeLab vocabulary (config/governance/edge_status_vocabulary.json).
EDGE_VERIFIED = "EDGE_VERIFIED"
NO_EDGE = "NO_EDGE"
EDGE_INSUFFICIENT = "INSUFFICIENT_EVIDENCE"


def gate_verdict(record, *, money_per_r=None, regime_of=None,
                 server_utc_offset_hours=None, market_state_of=None,
                 friction_authority_complete=False, mode=None):
    """Hand a collected run to the repo's existing gate
    (edgelab.robustness.evaluate) and express the result in EdgeLab's two
    independent axes: edge_status and lifecycle. Incomplete evidence (an
    unmapped field) gives INSUFFICIENT_EVIDENCE. EDGE_VERIFIED needs a
    VAL/HOLD run, a robustness PASS and friction authority; Tester costs are
    a model, so without measured friction the best is INSUFFICIENT_EVIDENCE.
    ``money_per_r`` is owner-given; risk sizing is owner-managed."""
    from bybit_ai_exec.edgelab import robustness

    phase = record["phase"]
    if server_utc_offset_hours is None and             record.get("server_utc_offset_hours") not in (None, ""):
        server_utc_offset_hours = record["server_utc_offset_hours"]
    out = {"mapping_version": EDGELAB_MAPPING_VERSION, "cost_label": COST_LABEL,
           "claim_scope": record.get("claim_scope"), "robustness": None,
           "reasons": []}
    try:
        trades = to_edgelab_trades(record, money_per_r=money_per_r,
                                   regime_of=regime_of,
                                   server_utc_offset_hours=server_utc_offset_hours,
                                   market_state_of=market_state_of)
    except Mt5BacktestError as exc:
        out.update(edge_status=EDGE_INSUFFICIENT,
                   lifecycle="DEV_SCREENED" if phase == "DEV" else "FROZEN_FOR_OOS")
        out["reasons"].append(str(exc))
        return out
    gate_in = [{"r": Decimal(str(e["r"])), "side": src["side"],
                "entry_utc": datetime.strptime(e["executed_at"],
                    "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc),
                "symbol": src["symbol"]}
               for e, src in zip(trades, record["trades"])]
    kwargs = {} if mode is None else {"mode": mode}
    res = robustness.evaluate(gate_in, **kwargs)
    out["robustness"] = res.decision
    if res.decision == robustness.FAIL:
        out["edge_status"] = NO_EDGE
        out["lifecycle"] = "DEV_REJECTED" if phase == "DEV" else "OOS_REJECTED"
    elif res.decision == robustness.PASS and phase != "DEV" \
            and friction_authority_complete:
        out["edge_status"] = EDGE_VERIFIED
        out["lifecycle"] = "EDGE_VERIFIED"
    else:
        out["edge_status"] = EDGE_INSUFFICIENT
        out["lifecycle"] = "DEV_SCREENED" if phase == "DEV" else "FROZEN_FOR_OOS"
        if res.decision == robustness.PASS:
            out["reasons"].append("DEV run or no friction authority: Tester "
                                  "costs are a model")
    return out


# --------------------------------------------------------------------------
# EdgeLab candidate ledger exposure (snapshot, read-only source)
# --------------------------------------------------------------------------

REJECTED_LIFECYCLES = {"DEV_REJECTED", "OOS_REJECTED", "VERIFICATION_FAILED",
                       "ARCHIVED"}
_ISO_WINDOW = re.compile(r"(\d{4}-\d{2}-\d{2})T[\d:]+Z to (\d{4}-\d{2}-\d{2})T")


def snapshot_edgelab_ledger(ledger_path):
    """Read ag-edgelab config/governance/candidate_ledger.json (read-only)
    and return the exposure snapshot: rejected candidates and consumed OOS
    windows."""
    data = _read_json(ledger_path)
    cands, windows = [], []
    for r in data.get("records", []):
        cid = r.get("CANDIDATE_ID", "")
        rejected = (r.get("lifecycle") in REJECTED_LIFECYCLES
                    or r.get("EDGE_STATUS") == NO_EDGE)
        cands.append({"candidate_id": cid, "status": r.get("STATUS"),
                      "edge_status": r.get("EDGE_STATUS"),
                      "lifecycle": r.get("lifecycle"), "refused": rejected})
        m = _ISO_WINDOW.search(str(r.get("OOS_WINDOW", "")))
        if m and r.get("OOS_ROLE") == "CONSUMED":
            windows.append({"candidate_id": cid, "from": m.group(1),
                            "to": m.group(2), "role": "CONSUMED"})
    return {"source": "ag-edgelab config/governance/candidate_ledger.json",
            "source_version": data.get("ledger_version"),
            "source_sha256": sha256_file(ledger_path),
            "candidates": cands, "consumed_windows": windows}


def check_edgelab_exposure(pkg: Package, unit, segment=None):
    """Refuse a unit whose EdgeLab candidate is rejected/archived, and a
    VAL/HOLD window that overlaps an OOS window EdgeLab already consumed."""
    path = pkg.root / "edgelab_exposure.json"
    if not path.exists():
        raise Mt5BacktestError("edgelab_exposure.json missing")
    snap = _read_json(path)
    cid = unit.get("edgelab_candidate_id")
    if cid:
        for c in snap["candidates"]:
            if c["refused"] and (c["candidate_id"] == cid or
                                 c["candidate_id"].startswith(cid + " ")):
                raise Mt5BacktestError(f"EdgeLab candidate {cid} is "
                                       f"{c['lifecycle']}/{c['edge_status']}; "
                                       f"refused")
    if segment is not None and segment["phase"] != "DEV":
        span = (_parse_date(segment["from_date"]), _parse_date(segment["to_date"]))
        for w in snap["consumed_windows"]:
            if _overlaps(span, (_parse_date(w["from"]), _parse_date(w["to"]))):
                raise Mt5BacktestError(f"window overlaps EdgeLab consumed OOS "
                                       f"{w['from']}..{w['to']} "
                                       f"({w['candidate_id']})")
