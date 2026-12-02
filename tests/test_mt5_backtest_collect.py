"""T-X1: parse a synthetic MT5 tester report, reconstruct trades, reconcile
net profit exactly, collect evidence, map to EdgeLab, verdict vocabulary."""
import json
from decimal import Decimal

import pytest

from bybit_ai_exec import mt5_backtest as m
from bybit_ai_exec.edgelab.holdout import HoldoutRegistry
from test_mt5_backtest_package import make_pkg

COLS = m.DEAL_COLUMNS
# Long 1.0 opened, partial close 0.4, final close 0.6; short 0.5 reversed by
# in/out 1.0 into long 0.5, closed. Swap credit (+0.30) on one deal.
DEALS = [
    ("2025.01.01 00:00:00", "1", "", "balance", "", "", "", "", "0.00", "0.00", "10 000.00", "10 000.00", ""),
    ("2025.01.02 04:00:00", "2", "EURUSD-VIP", "buy", "in", "1.00", "1.10000", "2", "-3.50", "0.00", "0.00", "9 996.50", ""),
    ("2025.01.02 12:00:00", "3", "EURUSD-VIP", "sell", "out", "0.40", "1.10500", "3", "-1.40", "0.00", "200.00", "10 195.10", "tp1"),
    ("2025.01.03 00:00:00", "4", "EURUSD-VIP", "sell", "out", "0.60", "1.09800", "4", "-2.10", "-1.20", "-120.00", "10 071.80", "sl"),
    ("2025.01.06 08:00:00", "5", "EURUSD-VIP", "sell", "in", "0.50", "1.09000", "5", "-1.75", "0.00", "0.00", "10 070.05", ""),
    ("2025.01.07 08:00:00", "6", "EURUSD-VIP", "buy", "in/out", "1.00", "1.08000", "6", "-3.50", "0.30", "500.00", "10 566.85", "rev"),
    ("2025.01.08 08:00:00", "7", "EURUSD-VIP", "sell", "out", "0.50", "1.08200", "7", "-1.75", "0.00", "100.00", "10 665.10", ""),
]
NET = sum(Decimal(d[8]) + Decimal(d[9]) + Decimal(d[10].replace(" ", ""))
          for d in DEALS[1:])


def report_html(*, net=NET, inputs=(("Lookback", "20"), ("Stop", "1.5")),
                symbol="EURUSD-VIP", dates="2025.01.01 - 2025.06.30",
                deals=DEALS, total_deals=None):
    def row(*cells):
        return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"
    head = [row("Expert:", "TestEA"), row("Symbol:", symbol),
            row("Period:", f"H4 ({dates})")]
    for i, (k, v) in enumerate(inputs):
        head.append(row("Inputs:" if i == 0 else "", f"{k}={v}"))
    head += [row("Company:", "Synthetic Broker Ltd"), row("Currency:", "USD"),
             row("Initial Deposit:", "10 000.00"), row("Leverage:", "1:100"),
             row("Server:", "Synthetic-Demo"), row("Build:", "5000"),
             row("History Quality:", "100%"),
             row("Total Net Profit:", f"{net:,.2f}".replace(",", " "),
                 "Gross Profit:", "800.00"),
             row("Total Deals:", str(total_deals if total_deals is not None
                                     else len(deals) - 1))]
    body = [row(*COLS)] + [row(*d) for d in deals] + [row("", "", "", "", "", "", "", "", "-15.85", "-0.90", "680.00", "10 665.10", "")]
    return ("<html><body><table>" + "".join(head) + "</table><table>" +
            "".join(body) + "</table></body></html>").encode("utf-16")


def report_xml(net=NET):
    rows = [("Symbol:", "EURUSD-VIP"), ("Total Net Profit:", f"{net:.2f}")]
    rows += [COLS] + [d for d in DEALS]
    xml = ['<?xml version="1.0"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"><Worksheet><Table>']
    for r in rows:
        xml.append("<Row>" + "".join(f"<Cell><Data>{c}</Data></Cell>" for c in r) + "</Row>")
    xml.append("</Table></Worksheet></Workbook>")
    return "".join(xml).encode("utf-8")


def test_parse_html_and_reconstruct_partials_and_reversal(tmp_path):
    p = tmp_path / "r.html"
    p.write_bytes(report_html())
    rep = m.parse_report(p)
    assert rep["header"]["build"] == "5000"
    assert rep["header"]["company"] == "Synthetic Broker Ltd"
    assert rep["inputs"] == {"Lookback": "20", "Stop": "1.5"}
    assert len(rep["deals"]) == len(DEALS)
    trades, total = m.reconcile(rep)
    assert total == NET == Decimal("665.10")
    assert [t.side for t in trades] == ["long", "short", "long"]
    assert trades[0].as_dict()["partial_closes"] == 1
    assert trades[0].net == Decimal("-3.50") + Decimal("198.60") + Decimal("-123.30")
    assert trades[1].swap == Decimal("0.30")  # credit kept signed


def test_parse_xml_spreadsheet(tmp_path):
    p = tmp_path / "r.xml"
    p.write_bytes(report_xml())
    trades, total = m.reconcile(m.parse_report(p))
    assert total == NET and len(trades) == 3


def test_reconciliation_refuses_one_cent_off(tmp_path):
    p = tmp_path / "r.html"
    p.write_bytes(report_html(net=NET + Decimal("0.01")))
    with pytest.raises(m.Mt5BacktestError, match="does not reconcile"):
        m.reconcile(m.parse_report(p))


def test_open_position_at_end_refused(tmp_path):
    p = tmp_path / "r.html"
    deals = DEALS[:3]
    net = sum(Decimal(d[8]) + Decimal(d[9]) + Decimal(d[10]) for d in deals[1:])
    p.write_bytes(report_html(net=net, deals=deals))
    with pytest.raises(m.Mt5BacktestError, match="still open"):
        m.reconcile(m.parse_report(p))


def test_deal_count_mismatch_refused(tmp_path):
    p = tmp_path / "r.html"
    p.write_bytes(report_html(total_deals=99))
    with pytest.raises(m.Mt5BacktestError, match="Total Deals"):
        m.reconcile(m.parse_report(p))


def _frozen(tmp_path, **kw):
    root, ea = make_pkg(tmp_path, **kw)
    pkg = m.Package.load(root)
    m.generate(pkg, "U1", "DEV1", ea_file=ea)
    m.build_manifest(pkg)
    return m.Package.load(root), ea


def test_collect_dev_run_writes_versioned_record(tmp_path):
    pkg, ea = _frozen(tmp_path)
    rp = tmp_path / "ReportTester.html"
    rp.write_bytes(report_html())
    rec = m.collect_run(pkg, "RUN-1", "U1", "DEV1", report_path=rp, ea_file=ea)
    assert rec["schema"] == m.SCHEMA_RUN
    assert rec["total_net_profit"] == "665.10"
    assert rec["terminal_build"] == "5000" and rec["server"] == "Synthetic-Demo"
    assert "not a Bybit claim" in rec["claim_scope"]
    saved = json.loads((pkg.root / "evidence/runs/RUN-1/run.json").read_text())
    assert saved["ea_sha256"] == m.sha256_file(ea)
    with pytest.raises(m.Mt5BacktestError, match="never overwritten"):
        m.collect_run(pkg, "RUN-1", "U1", "DEV1", report_path=rp, ea_file=ea)


@pytest.mark.parametrize("kw,match", [
    ({"symbol": "GBPUSD-VIP"}, "symbol"),
    ({"dates": "2025.01.01 - 2025.07.31"}, "lacks dates"),
    ({"inputs": (("Lookback", "21"), ("Stop", "1.5"))}, "inputs differ"),
])
def test_collect_identity_mismatch_refused(tmp_path, kw, match):
    pkg, ea = _frozen(tmp_path)
    rp = tmp_path / "r.html"
    rp.write_bytes(report_html(**kw))
    with pytest.raises(m.Mt5BacktestError, match=match):
        m.collect_run(pkg, "RUN-2", "U1", "DEV1", report_path=rp, ea_file=ea)
    assert not (pkg.root / "evidence/runs/RUN-2").exists()


def test_collect_without_freeze_refused(tmp_path):
    root, ea = make_pkg(tmp_path)
    rp = tmp_path / "r.html"
    rp.write_bytes(report_html())
    with pytest.raises(m.Mt5BacktestError, match="never frozen"):
        m.collect_run(m.Package.load(root), "R", "U1", "DEV1",
                      report_path=rp, ea_file=ea)


def test_collect_val_opens_window_once(tmp_path):
    root, ea = make_pkg(tmp_path, status="VAL_AUTHORIZED", auth="OWNER-1")
    pkg = m.Package.load(root)
    hold = HoldoutRegistry(tmp_path / "w.jsonl")
    hold.register(m.window_id("U1", pkg.segment("U1", "VAL1")))
    m.generate(pkg, "U1", "VAL1", holdout=hold, ea_file=ea)
    m.build_manifest(pkg)
    pkg = m.Package.load(root)
    rp = tmp_path / "r.html"
    rp.write_bytes(report_html(dates="2025.07.01 - 2025.09.30"))
    rec = m.collect_run(pkg, "V1", "U1", "VAL1", report_path=rp, ea_file=ea,
                        holdout=hold)
    assert rec["phase"] == "VAL"
    with pytest.raises(m.Mt5BacktestError, match="OPENED"):
        m.collect_run(pkg, "V2", "U1", "VAL1", report_path=rp, ea_file=ea,
                      holdout=hold)


def test_edgelab_mapping_refuses_unmapped_required_fields():
    rec = {"run_id": "R", "phase": "DEV", "trades": []}
    with pytest.raises(m.Mt5BacktestError, match="regime"):
        m.to_edgelab_trades(rec, money_per_r=100, server_utc_offset_hours=2)
    v = m.gate_verdict(rec, money_per_r=100)
    assert v["edge_status"] == "INSUFFICIENT_EVIDENCE"
    assert v["lifecycle"] == "DEV_SCREENED"
    assert v["mapping_version"] == m.EDGELAB_MAPPING_VERSION
    assert v["cost_label"].startswith("MODEL")


def test_edgelab_mapping_and_small_sample_verdict(tmp_path):
    pkg, ea = _frozen(tmp_path)
    rp = tmp_path / "r.html"
    rp.write_bytes(report_html())
    rec = m.collect_run(pkg, "RUN-3", "U1", "DEV1", report_path=rp, ea_file=ea)
    ms = lambda t: "c" * 64
    trades = m.to_edgelab_trades(rec, money_per_r=100, regime_of=lambda t: "TREND",
                                 server_utc_offset_hours=2, market_state_of=ms)
    assert trades[0]["executed_at"] == "2025-01-02T02:00:00Z"
    v = m.gate_verdict(rec, money_per_r=100, regime_of=lambda t: "TREND",
                       server_utc_offset_hours=2, market_state_of=ms)
    assert v["robustness"] == "INSUFFICIENT_EVIDENCE"
    assert v["edge_status"] == "INSUFFICIENT_EVIDENCE"


def test_pass_without_friction_authority_is_not_edge_verified(monkeypatch):
    from bybit_ai_exec.edgelab import robustness

    class R:
        decision = robustness.PASS
    monkeypatch.setattr(robustness, "evaluate", lambda *a, **k: R())
    rec = {"run_id": "R", "phase": "HOLD", "trades": []}
    kw = dict(money_per_r=1, regime_of=lambda t: "X", server_utc_offset_hours=0,
              market_state_of=lambda t: "a" * 64)
    assert m.gate_verdict(rec, **kw)["edge_status"] == "INSUFFICIENT_EVIDENCE"
    v = m.gate_verdict(rec, friction_authority_complete=True, **kw)
    assert v["edge_status"] == v["lifecycle"] == "EDGE_VERIFIED"


# EdgeLab TradeOutcome (ag-edgelab verification/evidence.py) is extra="forbid".
EDGELAB_TRADEOUTCOME_FIELDS = {
    "trade_id", "executed_at", "r", "regime", "market_state_sha256",
    "gross_r", "spread_cost_r", "commission_cost_r", "slippage_cost_r",
    "funding_cost_r"}
EDGELAB_REQUIRED = {"trade_id", "executed_at", "r", "regime",
                    "market_state_sha256"}


def test_edgelab_output_matches_tradeoutcome_field_list(tmp_path):
    assert set(m.EDGELAB_FIELD_MAP) == EDGELAB_TRADEOUTCOME_FIELDS
    assert {k for k, v in m.EDGELAB_FIELD_MAP.items()
            if v[0] == "required"} == EDGELAB_REQUIRED
    pkg, ea = _frozen(tmp_path)
    rp = tmp_path / "r.html"
    rp.write_bytes(report_html())
    rec = m.collect_run(pkg, "RUN-4", "U1", "DEV1", report_path=rp, ea_file=ea)
    out = m.to_edgelab_trades(rec, money_per_r=100, regime_of=lambda t: "T",
                              server_utc_offset_hours=2,
                              market_state_of=lambda t: "d" * 64)
    for t in out:
        assert set(t) == EDGELAB_TRADEOUTCOME_FIELDS  # no extras (side, symbol)
        assert all(t[k] not in (None, "") for k in EDGELAB_REQUIRED)
        for k in ("spread_cost_r", "commission_cost_r", "slippage_cost_r",
                  "funding_cost_r"):
            assert t[k] is None or t[k] >= 0


def test_missing_market_state_gives_insufficient_evidence():
    rec = {"run_id": "R", "phase": "VAL", "trades": []}
    v = m.gate_verdict(rec, money_per_r=1, regime_of=lambda t: "X",
                       server_utc_offset_hours=0)
    assert v["edge_status"] == "INSUFFICIENT_EVIDENCE"
    assert "market_state_sha256" in " ".join(v["reasons"])


def test_segment_utc_offset_recorded_and_applied(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from bybit_ai_exec.edgelab import robustness

    root, ea = make_pkg(tmp_path)
    (root / "run_segments.csv").write_text(
        "unit_id,segment_id,phase,from_date,to_date,server_utc_offset,note\n"
        "U1,DEV1,DEV,2025.01.01,2025.06.30,2,\n", encoding="utf-8")
    pkg = m.Package.load(root)
    m.generate(pkg, "U1", "DEV1", ea_file=ea)
    m.build_manifest(pkg)
    rp = tmp_path / "r.html"
    rp.write_bytes(report_html())
    rec = m.collect_run(m.Package.load(root), "RUN-TZ", "U1", "DEV1",
                        report_path=rp, ea_file=ea)
    assert rec["server_utc_offset_hours"] == "2"
    seen = {}

    class R:
        decision = robustness.INSUFFICIENT_EVIDENCE

    def fake(trades, **kw):
        seen["t"] = trades
        return R()
    monkeypatch.setattr(robustness, "evaluate", fake)
    v = m.gate_verdict(rec, money_per_r=100, regime_of=lambda t: "T",
                       market_state_of=lambda t: "e" * 64)  # no owner offset
    assert not v["reasons"]
    assert seen["t"][0]["entry_utc"] == datetime(2025, 1, 2, 2, 0,
                                                 tzinfo=timezone.utc)
