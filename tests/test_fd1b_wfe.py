"""D45 synthetic fixed-cell fold/boundary/accounting regressions."""
import importlib.util
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

from bybit_ai_exec import b1_walkforward as b1
from bybit_ai_exec.accounting import AccountingError, LedgerSink
from bybit_ai_exec.edgelab import fd1b_wfe as w
from bybit_ai_exec.edgelab.stage_config import load_config
from bybit_ai_exec.ledger import Ledger
from bybit_ai_exec.seal import SEAL_CUTOFF_UTC, SealRefusal
from bybit_ai_exec.strategy.opening_range_fade import Bar
from test_fd1b import bars as trend_bars, manifest


def flat(n):
    start = datetime(2021, 1, 1, tzinfo=timezone.utc)
    return [Bar(start + i*w.STEP, D(100), D(101), D(99), D(100)) for i in range(n)]


def rising(n=400):
    start = datetime(2021, 1, 1, tzinfo=timezone.utc)
    return [Bar(start + i*w.STEP, D(100+i), D(100+i)+D("0.5"),
                D(100+i)-D("0.5"), D(100+i)) for i in range(n)]


def sim(data, start, end, hook=lambda _: None):
    return w.simulate_window(data, (40, 10, 150), start, end, D("0.0008"),
                             dataset_identity="fixture", on_evaluation=hook)


def test_complete_fold_dates_and_no_tail():
    data = flat(4350)  # 725 days: exactly two folds.
    plan = w.folds(data)
    assert len(plan) == 2
    s = data[0].open_utc
    for k, f in enumerate(plan):
        boundary = s + timedelta(days=365+180*k)
        assert f == dict(fold=k, train_start=s, train_end=boundary,
                         test_start=boundary, test_end=boundary+timedelta(days=180))
    assert len(w.folds(data[:-1])) == 1
    assert w.folds(data[:3269]) == []


def test_flat_start_warmup_and_boundary_censoring():
    data = rising()
    start, end = data[200].open_utc, data[230].open_utc
    pop = sim(data, start, end)
    assert pop["trades"] == [] and len(pop["unresolved"]) == 1
    u = pop["unresolved"][0]
    assert u["entry_index"] == 199 and u["entry_decision_utc"] == start
    assert u["status"] == "UNRESOLVED_AT_BOUNDARY"
    assert "net_r" not in u and "exit_price" not in u
    assert pop["position_at_start"] == "FLAT"


def test_stop_at_last_observed_bar_is_resolved_not_forced():
    data = rising()
    start, end = data[200].open_utc, data[230].open_utc
    data[229] = replace(data[229], low=D(1))
    pop = sim(data, start, end)
    assert len(pop["trades"]) == 1 and not pop["unresolved"]
    t = pop["trades"][0]
    assert t["exit_index"] == 229 and t["exit_observed_close_utc"] == end
    assert t["exit_price"] == t["stop"]
    assert t["gross_r"] == D(-1) and t["gross_r"]-t["cost_r"] == t["net_r"]


def test_future_ohlc_cannot_resolve_an_open_boundary_position():
    data = rising()
    start, end = data[200].open_utc, data[230].open_utc
    original = sim(data, start, end)
    altered = [replace(b, high=D(999999), low=D(1), close=D(5)) if i >= 230 else b
               for i, b in enumerate(data)]
    assert sim(altered, start, end) == original


def test_completed_trades_match_canonical_engine_without_final_mark_to_market():
    data = trend_bars(1000)
    pop = sim(data, data[0].open_utc, data[-1].open_utc+w.STEP)
    canonical = b1._simulate(data, entry_lookback=40, exit_lookback=10,
        ema_period=150, rt_cost=D("0.0008"), records=True,
        scan_origin=b1.reference_scan_origin(40,150), final_bar_entry=False,
        on_evaluation=lambda *_: None)
    if pop["unresolved"]:
        assert canonical[-1]["entry_index"] == pop["unresolved"][0]["entry_index"]
        canonical = canonical[:-1]
    assert len(pop["trades"]) == len(canonical) > 0
    for actual, expected in zip(pop["trades"], canonical):
        for key in ("entry_index","exit_index","entry","stop","side","gross_r","cost_r","r","bars_held"):
            assert actual[key] == expected[key]


@pytest.mark.parametrize("ins,outs,expected", [([2,4],[1,2],D("0.5")),
    ([1,1],[0,0],D(0)), ([1,1],[-1,-1],D(-1)), ([],[1],None),
    ([1],[],None), ([0],[1],None), ([-1],[1],None)])
def test_existing_ratio_arithmetic_and_nulls(ins, outs, expected):
    pop = lambda rs: {"trades":[{"net_r":D(r)} for r in rs]}
    result = w.ratio(pop(ins),pop(outs))
    assert result["wfe"] == expected
    assert bool(result["undefined_reason"]) == (expected is None)
    assert result["descriptive_not_gate"] is True


def evaluate(tmp_path, data, **changes):
    rows, order = [], []
    args = dict(manifest=manifest(n=len(data)), config=load_config(), rt_cost=D("0.0008"),
                code_identity={"head":"fixture"},protocol_sha256="a"*64,
                sink=LedgerSink(tmp_path/"proposal.jsonl"),
                on_population=lambda row:(rows.append(row),order.append("cell")),
                on_plan=lambda plan:order.append("plan"))
    args.update(changes)
    result = w.evaluate(data, **args)
    return result, rows, order


def test_all_27_cells_two_roles_two_folds_accounted_even_when_empty(tmp_path):
    result,rows,order = evaluate(tmp_path,flat(4350))
    assert order[0] == "plan" and len(rows) == 108
    assert len({r.content_key() for r in rows}) == 108
    assert len(result["per_cell_fold"]) == 54
    assert all(r.setups==0 for r in rows)
    assert all(p["sample_annotation"]=="INSUFFICIENT_SAMPLE" for p in result["populations"])
    assert all(m["wfe"] is None for m in result["per_cell_fold"])
    assert result["selection"]=="NONE" and result["pooled_wfe"] is None


def test_identity_reruns_and_changed_protocol_or_cost(tmp_path):
    data = flat(3270)
    _,a,_ = evaluate(tmp_path,data,cells=((40,10,150),))
    _,b,_ = evaluate(tmp_path,data,cells=((40,10,150),))
    _,c,_ = evaluate(tmp_path,data,cells=((40,10,150),),protocol_sha256="b"*64)
    _,d,_ = evaluate(tmp_path,data,cells=((40,10,150),),rt_cost=D("0.001"))
    led=Ledger(tmp_path/'empty.jsonl')
    ids=lambda rs:{led.identity_of(r) for r in rs}
    assert ids(a)==ids(b) and ids(a).isdisjoint(ids(c)) and ids(a).isdisjoint(ids(d))


def test_no_complete_fold_reports_unavailable_without_evaluations(tmp_path):
    result,rows,order = evaluate(tmp_path,flat(100))
    assert not rows and order==["plan"]
    assert result["unavailable_reason"] and not result["per_cell_fold"]


def test_plan_must_succeed_before_simulation(tmp_path, monkeypatch):
    monkeypatch.setattr(w,"simulate_window",lambda *a,**k:pytest.fail("evaluation before plan"))
    def fail(_): raise OSError("cannot persist fold plan")
    with pytest.raises(OSError,match="persist"):
        evaluate(tmp_path,flat(3270),on_plan=fail)


def test_scope_gap_seal_and_hook_refusals(tmp_path):
    data=flat(3270)
    with pytest.raises(AccountingError):
        evaluate(tmp_path,data,on_population=None)
    with pytest.raises(w.FD1bRefusal,match="grid"):
        evaluate(tmp_path,data,cells=((41,10,150),))
    with pytest.raises(w.FD1bRefusal,match="contiguous"):
        w.folds(data[:100]+data[101:])
    sealed=[replace(data[0],open_utc=SEAL_CUTOFF_UTC)]
    with pytest.raises(SealRefusal): w.folds(sealed)


def test_disabled_descriptive_wfe_does_not_change_counts_or_sample_annotations(tmp_path, monkeypatch):
    data=flat(3270)
    enabled,rows,_=evaluate(tmp_path,data,cells=((40,10,150),))
    cfg=load_config()
    flags=dict(cfg.descriptive_metrics);flags["wfe"]=False
    disabled=replace(cfg,descriptive_metrics=flags)
    monkeypatch.setattr(w,"ratio",lambda *_:pytest.fail("disabled WFE computed"))
    result,new_rows,_=evaluate(tmp_path,data,cells=((40,10,150),),config=disabled)
    assert [r.setups for r in rows]==[r.setups for r in new_rows]
    assert [p["sample_annotation"] for p in enabled["populations"]]==[
        p["sample_annotation"] for p in result["populations"]]
    assert result["per_cell_fold"][0]["undefined_reason"]=="WFE descriptive flag disabled"


def test_driver_wfe_actual_fold_and_proposal_integration(tmp_path,monkeypatch):
    root=Path(__file__).resolve().parents[1]
    spec=importlib.util.spec_from_file_location("wfe_fold_driver",root/'scripts/fd1b_development.py')
    driver=importlib.util.module_from_spec(spec);spec.loader.exec_module(driver)
    data=flat(3270);m=manifest(n=len(data))
    monkeypatch.setattr(driver,"load_development",lambda *_:(data,m))
    for f in ['baseline.jsonl','provenance.jsonl']:(tmp_path/f).write_text('')
    assert driver.main(['--data',str(tmp_path/'synthetic.csv'),
        '--manifest',str(tmp_path/'synthetic.json'),
        '--baseline-ledger',str(tmp_path/'baseline.jsonl'),
        '--baseline-provenance',str(tmp_path/'provenance.jsonl'),
        '--out',str(tmp_path/'run'),'--with-wfe'])==0
    result=json.loads((tmp_path/'run/run.json').read_text())
    wf=result['wfe_development']
    assert len(wf['folds'])==1 and len(wf['populations'])==54
    assert len(wf['per_cell_fold'])==27 and wf['selection']=='NONE'
    assert json.loads((tmp_path/'run/wfe-fold-plan.json').read_text())==wf['folds']
    rows=[json.loads(s) for s in (tmp_path/'run/proposed_rows.jsonl').read_text().splitlines()]
    assert len([r for r in rows if dict(r['params']).get('stage')=='fd1b-development-wfe'])==54
    assert result['accounting']['after']['rows']==len(rows)
    assert result['accounting']['after']['all_n']==len(rows)
    assert not (tmp_path/'baseline.jsonl').read_text()


def test_driver_wfe_opt_in_synthetic_no_fold(tmp_path):
    root=Path(__file__).resolve().parents[1]
    spec=importlib.util.spec_from_file_location("wfe_driver",root/'scripts/fd1b_development.py')
    driver=importlib.util.module_from_spec(spec);spec.loader.exec_module(driver)
    raw=b'bar_open_utc,open,high,low,close,volume,turnover\n2024-01-01T00:00:00Z,100,101,99,100,1,100\n'
    (tmp_path/'data.csv').write_bytes(raw)
    m=manifest(raw,n=1);m['last_bar_utc']='2024-01-01T00:00:00Z'
    (tmp_path/'manifest.json').write_text(json.dumps(m))
    for f in ['baseline.jsonl','provenance.jsonl']:(tmp_path/f).write_text('')
    args=['--data',str(tmp_path/'data.csv'),'--manifest',str(tmp_path/'manifest.json'),
          '--baseline-ledger',str(tmp_path/'baseline.jsonl'),
          '--baseline-provenance',str(tmp_path/'provenance.jsonl'),
          '--out',str(tmp_path/'run'),'--with-wfe']
    assert driver.main(args)==0
    result=json.loads((tmp_path/'run/run.json').read_text())
    assert (tmp_path/'run/wfe-fold-plan.json').read_text()=='[]'
    assert result['wfe_development']['unavailable_reason']
    assert result['accounting']['proposed_rows']==54
    assert not (tmp_path/'baseline.jsonl').read_text()
