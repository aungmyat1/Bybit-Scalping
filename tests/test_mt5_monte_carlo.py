"""T-X8: Monte Carlo on MT5 Tester deals. ENGINEERING_ONLY, report-only."""
from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import mt5_monte_carlo as mc  # noqa: E402
from bybit_ai_exec import mt5_backtest as m  # noqa: E402

TRADE_HEADER = ",".join(mc.TRADE_COLUMNS)


def _trades_csv(path, rows):
    """A `B1_trades_<symbol>.csv` with the EA's columns."""
    lines = [TRADE_HEADER]
    for side, entry, stop, exit_price in rows:
        lines.append(f"2025.01.01 00:00:00,{side},{entry},{stop},"
                     f"2025.01.02 00:00:00,{exit_price},TRAIL")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _report_xml(path, deals):
    """A minimal Tester report: the deals table is all this script reads."""
    rows = [m.DEAL_COLUMNS] + [tuple(d) for d in deals]
    xml = ['<?xml version="1.0"?><Workbook '
           'xmlns="urn:schemas-microsoft-com:office:spreadsheet">'
           '<Worksheet><Table>']
    for row in rows:
        xml.append("<Row>" + "".join(f"<Cell><Data>{c}</Data></Cell>"
                                     for c in row) + "</Row>")
    xml.append("</Table></Worksheet></Workbook>")
    path.write_text("".join(xml), encoding="utf-8")
    return path


def _deal(deal_id, typ, direction, price, symbol="BTCUSD"):
    return (f"2025.01.0{deal_id} 00:00:00", str(deal_id), symbol, typ,
            direction, "1.00", price, str(deal_id), "0.00", "0.00", "0.00",
            "10000.00", "")


def test_r_comes_from_the_trades_own_stop(tmp_path):
    # Long 100 -> 110 with a stop at 95 is +2R; short 120 -> 114 with a stop at
    # 126 is +1R. Neither number depends on the lot size or the account.
    path = _trades_csv(tmp_path / "t.csv", [("Buy", "100", "95", "110"),
                                            ("Sell", "120", "126", "114")])
    rows = mc.read_trades(path)
    assert [row["r"] for row in rows] == [Decimal("2"), Decimal("1")]
    assert [row["risk"] for row in rows] == [Decimal("5"), Decimal("6")]


def test_a_non_positive_stop_distance_is_refused(tmp_path):
    path = _trades_csv(tmp_path / "t.csv", [("Buy", "100", "100", "110")])
    with pytest.raises(mc.MonteCarloError, match="non-positive stop distance"):
        mc.read_trades(path)


def test_an_empty_trades_file_is_refused(tmp_path):
    path = tmp_path / "t.csv"
    path.write_text(TRADE_HEADER + "\n", encoding="utf-8")
    with pytest.raises(mc.MonteCarloError, match="no trades"):
        mc.read_trades(path)


def test_simulate_refuses_an_empty_sequence():
    with pytest.raises(mc.MonteCarloError, match="no trades to shuffle"):
        mc.simulate([])


def test_a_known_sequence_gives_a_known_drawdown():
    # Cumulative 1, 0, -1, 1: peak 1, trough -1, so the drawdown is 2R.
    values = [Decimal("1"), Decimal("-1"), Decimal("-1"), Decimal("2")]
    assert mc.max_drawdown_r(values) == Decimal("2")
    assert mc.longest_losing_streak(values) == 2


def test_an_all_winning_input_gives_zero_drawdown():
    values = [Decimal("1"), Decimal("2"), Decimal("3")]
    result = mc.simulate(values, n=50, seed=7)
    assert result["worst_max_drawdown_r"] == 0
    assert result["p95_max_drawdown_r"] == 0
    assert result["longest_losing_streak"] == 0


def test_a_fixed_seed_is_reproducible():
    values = [Decimal(str(v)) for v in (1, -1, 2, -2, 0.5, -0.5, 3, -1.5)]
    first = mc.simulate(values, n=200, seed=7)
    second = mc.simulate(values, n=200, seed=7)
    assert first == second
    assert first["seed"] == 7 and first["n"] == 200


def test_a_different_seed_moves_the_distribution():
    values = [Decimal(str(v)) for v in (1, -1, 2, -2, 0.5, -0.5, 3, -1.5)]
    assert mc.simulate(values, n=200, seed=7) != mc.simulate(values, n=200,
                                                             seed=8)


def test_the_percentiles_are_ordered():
    values = [Decimal(str(v)) for v in (1, -1, 2, -2, 0.5, -0.5, 3, -1.5)]
    result = mc.simulate(values, n=500, seed=7)
    assert (result["p50_max_drawdown_r"] <= result["p95_max_drawdown_r"]
            <= result["p99_max_drawdown_r"]
            <= result["worst_max_drawdown_r"])


def test_slippage_noise_is_off_by_default_and_never_guessed():
    values = [Decimal(str(v)) for v in (1, -1, 2, -2)]
    assert mc.simulate(values, n=50, seed=7)["slippage_noise_r"] == 0
    noisy = mc.simulate(values, n=50, seed=7, slippage_noise_r=Decimal("0.1"))
    assert noisy["slippage_noise_r"] == Decimal("0.1")
    assert noisy != mc.simulate(values, n=50, seed=7)
    with pytest.raises(mc.MonteCarloError, match="slippage noise"):
        mc.simulate(values, n=50, seed=7, slippage_noise_r=Decimal("-0.1"))


def test_a_report_is_paired_with_the_stops_export(tmp_path):
    # Long 100 -> 110 (stop 95, +2R), short 120 -> 114 (stop 126, +1R).
    report = _report_xml(tmp_path / "r.xml", [
        _deal(1, "buy", "in", "100.00"),
        _deal(2, "sell", "out", "110.00"),
        _deal(3, "sell", "in", "120.00"),
        _deal(4, "buy", "out", "114.00"),
    ])
    stops = _trades_csv(tmp_path / "t.csv", [("Buy", "100", "95", "110"),
                                             ("Sell", "120", "126", "114")])
    values, _header = mc.read_report(report, stops=stops)
    assert values == [Decimal("2"), Decimal("1")]


def test_a_report_without_enough_stops_is_refused(tmp_path):
    report = _report_xml(tmp_path / "r.xml", [
        _deal(1, "buy", "in", "100.00"),
        _deal(2, "sell", "out", "110.00"),
        _deal(3, "sell", "in", "120.00"),
        _deal(4, "buy", "out", "114.00"),
    ])
    stops = _trades_csv(tmp_path / "t.csv", [("Buy", "100", "95", "110")])
    with pytest.raises(mc.MonteCarloError, match="no stop distance left"):
        mc.read_report(report, stops=stops)


def test_the_label_is_engineering_only_even_for_a_named_broker():
    # Fail closed: this script cannot prove D0 cleanliness, so a named source
    # does not lift the label.
    label, reason = mc.source_label({"company": "Synthetic Broker Ltd",
                                     "server": "Synthetic-Demo"})
    assert label == "ENGINEERING_ONLY"
    assert "Synthetic Broker Ltd" in reason
    assert mc.source_label(None)[0] == "ENGINEERING_ONLY"


def test_the_report_says_v6_was_not_evaluated_without_a_tolerance(tmp_path):
    path = _trades_csv(tmp_path / "t.csv", [("Buy", "100", "95", "110")])
    values = [row["r"] for row in mc.read_trades(path)]
    result = mc.simulate(values, n=20, seed=7)
    text = mc.render(result, source=path, digest="0" * 64,
                     label="ENGINEERING_ONLY", reason="test")
    assert "V6 not evaluated (no owner tolerance)." in text
    assert "ENGINEERING_ONLY" in text


def test_a_tolerance_runs_the_v6_gate(tmp_path, monkeypatch, capsys):
    # Long 100 -> 90 with a stop at 95 is -2R; short 120 -> 114 with a stop at
    # 126 is +1R. Either order draws down 2R, so the tolerance decides.
    path = _trades_csv(tmp_path / "t.csv", [("Buy", "100", "95", "90"),
                                            ("Sell", "120", "126", "114")])
    monkeypatch.setattr(sys, "argv", ["mt5_monte_carlo.py", "--trades",
                                      str(path), "--n", "20", "--tolerance-r",
                                      "100"])
    assert mc.main() == 0
    assert "V6: pass" in capsys.readouterr().out

    monkeypatch.setattr(sys, "argv", ["mt5_monte_carlo.py", "--trades",
                                      str(path), "--n", "20", "--tolerance-r",
                                      "0.5"])
    assert mc.main() == 0
    assert "V6: fail" in capsys.readouterr().out


def test_a_report_without_stops_is_refused_by_the_cli(tmp_path, monkeypatch,
                                                      capsys):
    report = _report_xml(tmp_path / "r.xml", [_deal(1, "buy", "in", "100.00"),
                                              _deal(2, "sell", "out", "110.00")])
    monkeypatch.setattr(sys, "argv", ["mt5_monte_carlo.py", "--report",
                                      str(report)])
    assert mc.main() == 2
    assert "--stops" in capsys.readouterr().err


def test_the_cli_prints_the_seed_n_and_input_hash(tmp_path, monkeypatch,
                                                  capsys):
    path = _trades_csv(tmp_path / "t.csv", [("Buy", "100", "95", "110"),
                                            ("Sell", "120", "126", "114")])
    monkeypatch.setattr(sys, "argv", ["mt5_monte_carlo.py", "--trades",
                                      str(path), "--n", "20", "--seed", "7"])
    assert mc.main() == 0
    out = capsys.readouterr().out
    assert "N=20, seed 7" in out
    assert mc.sha256_file(path) in out
