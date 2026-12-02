"""Offline CLI for the governed MT5 backtest package (D25, T-X1).

Never launches terminal64.exe, MetaEditor or the Strategy Tester.

    python mt5/backtest/tools/mt5bt.py validate
    python mt5/backtest/tools/mt5bt.py build-manifest
    python mt5/backtest/tools/mt5bt.py readiness UNIT SEGMENT
    python mt5/backtest/tools/mt5bt.py generate UNIT SEGMENT [--ea-file PATH]
    python mt5/backtest/tools/mt5bt.py collect RUN_ID UNIT SEGMENT --report PATH --ea-file PATH
    python mt5/backtest/tools/mt5bt.py register-window UNIT SEGMENT --initial UNSEEN|SEEN
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec.edgelab.holdout import HoldoutRegistry  # noqa: E402
from bybit_ai_exec import mt5_backtest as m  # noqa: E402

PKG = ROOT / "mt5" / "backtest"


def _holdout(pkg):
    rel = pkg.config.get("holdout_registry")
    return HoldoutRegistry(ROOT / rel) if rel else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", default=str(PKG))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    sub.add_parser("build-manifest")
    for name in ("readiness", "generate", "register-window"):
        p = sub.add_parser(name)
        p.add_argument("unit")
        p.add_argument("segment")
        if name == "generate":
            p.add_argument("--ea-file")
        if name == "register-window":
            p.add_argument("--initial", choices=("UNSEEN", "SEEN"), required=True)
            p.add_argument("--note", default="")
    p = sub.add_parser("collect")
    p.add_argument("run_id")
    p.add_argument("unit")
    p.add_argument("segment")
    p.add_argument("--report", required=True)
    p.add_argument("--ea-file", required=True)
    a = ap.parse_args(argv)
    pkg = m.Package.load(a.package)
    try:
        if a.cmd == "validate":
            problems = m.validate(pkg)
            for x in problems:
                print("PROBLEM:", x)
            print("VALID" if not problems else f"{len(problems)} problem(s)")
            return 0 if not problems else 1
        if a.cmd == "build-manifest":
            print(m.build_manifest(pkg)["manifest_sha256"])
            return 0
        if a.cmd == "readiness":
            res = m.readiness(pkg, a.unit, a.segment, holdout=_holdout(pkg))
            for name, state, why in res["checks"]:
                print(f"{state:8} {name}  {why}")
            print("READY" if res["ready"] else "NOT READY")
            return 0 if res["ready"] else 1
        if a.cmd == "generate":
            rec = m.generate(pkg, a.unit, a.segment, holdout=_holdout(pkg),
                             ea_file=a.ea_file)
            print(json.dumps(rec, indent=2))
            return 0
        if a.cmd == "register-window":
            seg = pkg.segment(a.unit, a.segment)
            _holdout(pkg).register(m.window_id(a.unit, seg),
                                   initial=a.initial, note=a.note)
            return 0
        if a.cmd == "collect":
            rec = m.collect_run(pkg, a.run_id, a.unit, a.segment,
                                report_path=a.report, ea_file=a.ea_file,
                                holdout=_holdout(pkg))
            print(f"collected {rec['run_id']}: net {rec['total_net_profit']}, "
                  f"{len(rec['trades'])} trades, reconciled")
            return 0
    except m.Mt5BacktestError as exc:
        print("REFUSED:", exc)
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
