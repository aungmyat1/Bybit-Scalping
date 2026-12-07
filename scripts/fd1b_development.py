"""D41 Card C: offline BTC H4 B1 development, proposals only.

Requires an existing valid 01A manifest and an empty output directory outside
the checkout. No data download, legacy provenance reconstruction or real-ledger
append. A refusal is evidence of missing prerequisites, not zero trades.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec.accounting import LedgerSink, file_sha256  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.edgelab.fd1b import evaluate, load_development, json_default  # noqa: E402
from bybit_ai_exec.edgelab.stage1 import CostModel  # noqa: E402
from bybit_ai_exec.edgelab.stage_config import load_config  # noqa: E402
from bybit_ai_exec.ledger import Ledger  # noqa: E402


def source_identity():
    # Evaluated source and all dependencies, including uncommitted bytes. No
    # secrets, data, generated output or environment configuration is inspected.
    paths = sorted((ROOT / "src" / "bybit_ai_exec").rglob("*.py"))
    paths += [Path(__file__)]
    hashes = {p.relative_to(ROOT).as_posix(): file_sha256(p) for p in paths}
    return {"head": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "source_sha256": hashes,
        "aggregate_sha256": hashlib.sha256(json.dumps(
            hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/BTCUSDT_240m_bars.csv")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/BTCUSDT_240m_manifest.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--with-wfe", action="store_true",
                        help="D45 fixed-cell development folds; requires separate preflight/admission")
    parser.add_argument("--baseline-ledger", type=Path,
                        default=ROOT / "docs/evidence/trials.jsonl")
    parser.add_argument("--baseline-provenance", type=Path,
                        default=ROOT / "docs/evidence/trial_provenance.jsonl")
    args = parser.parse_args(argv)
    out = args.out.resolve()
    if out.is_relative_to(ROOT) or (out.exists() and any(out.iterdir())):
        parser.error("--out must be empty and outside the checkout")
    out.mkdir(parents=True, exist_ok=True)
    code = source_identity()
    try:
        bars, manifest = load_development(args.data, args.manifest)
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        refusal = {"status": "BLOCKED_BEFORE_EVALUATION", "reason": str(exc),
                   "code_identity": code,
                   "manifest_sha256": file_sha256(args.manifest)
                   if args.manifest.is_file() else None,
                   "evaluations": 0, "new_proposal_rows": 0,
                   "funding": "OMITTED", "bars_evaluated": 0}
        (out / "refusal.json").write_text(json.dumps(refusal, indent=2), encoding="utf-8")
        print(f"BLOCKED_BEFORE_EVALUATION: {exc}")
        return 2
    # Both accounting files must be copied: otherwise proven legacy aliases
    # disappear and the measured N impact would be wrong.
    copied = out / "accounting"
    copied.mkdir()
    ledger_path = copied / "trials.jsonl"
    shutil.copyfile(args.baseline_ledger, ledger_path)
    shutil.copyfile(args.baseline_provenance,
                    copied / "trial_provenance.jsonl")
    before_ledger = Ledger(ledger_path)
    before = {"rows": len(before_ledger.entries()), "all_n": before_ledger.trial_count(),
              "trend_n": before_ledger.trial_count(rule="trend_following")}
    known = before_ledger.identities()
    proposal = LedgerSink(out / "proposed_rows.jsonl")
    proposal.refuse_real_ledger(why="FD-1b proposal")
    proposal.path.touch()
    proposed = []
    events = []

    def hook(row):
        identity = before_ledger.identity_of(row)
        new = identity not in known
        events.append({"content_key": row.content_key(),
                       "reconciled_identity": identity, "new": new})
        if new:
            proposal.append(row)
            LedgerSink(ledger_path).append(row)
            known.add(identity)
            proposed.append(row)

    result = evaluate(bars, manifest=manifest, config=load_config(),
                      cost=CostModel(round_trip_cost(entry_is_maker=True,
                                                    exit_is_maker=True)),
                      code_identity=code, sink=proposal, on_population=hook)
    if args.with_wfe:
        from bybit_ai_exec.edgelab import fd1b_wfe
        protocol = ROOT / "docs/06-plans/FD1B_WFE_PROTOCOL.md"

        def persist_plan(plan):
            (out / "wfe-fold-plan.json").write_text(
                json.dumps(plan, default=json_default, indent=2), encoding="utf-8")

        result["wfe_development"] = fd1b_wfe.evaluate(
            bars, manifest=manifest, config=load_config(),
            rt_cost=round_trip_cost(entry_is_maker=True, exit_is_maker=True),
            code_identity=code, protocol_sha256=file_sha256(protocol),
            sink=proposal, on_population=hook, on_plan=persist_plan)
        for population in result["populations"]:
            population["undefined_reasons"]["wfe"] = (
                "pooled/window WFE not assigned; see separate development per-cell/fold table")
    after_ledger = Ledger(ledger_path)
    result["accounting"] = {
        "before": before,
        "after": {"rows": len(after_ledger.entries()), "all_n": after_ledger.trial_count(),
                  "trend_n": after_ledger.trial_count(rule="trend_following")},
        "events": events, "proposed_rows": len(proposed),
        "proposal_sha256": file_sha256(proposal.path),
        "copied_provenance_sha256": file_sha256(copied / "trial_provenance.jsonl"),
        "status": "PENDING_EXACT_ROW_APPROVAL" if proposed else "NO_NEW_ROWS"}
    (out / "run.json").write_text(json.dumps(result, default=json_default,
                                            sort_keys=True, indent=2), encoding="utf-8")
    print(f"Evaluated {len(result['populations'])} populations; "
          f"{len(proposed)} proposed rows. Funding OMITTED. No verification.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
