import pytest
from decimal import Decimal
from bybit_ai_exec.risk.engine import *
from datetime import datetime,timezone,timedelta
def test_floor_sizing():
    qty,risk=size(100,1,100,90,.03,.01)
    assert qty==Decimal("0.09") and risk==Decimal("0.90")
def test_minimum_lot_over_budget_fails():
    with pytest.raises(RiskError,match="min lot"): size(100,.1,200,100,.01,.02)
def test_daily_loss_and_leverage(tmp_path):
    assert check_daily_loss(-2.99,100)
    assert not check_daily_loss(-3,100)
    with pytest.raises(RiskError): assert_leverage(11)
    assert_leverage(10)
def test_kill_switch(tmp_path):
    p=tmp_path/"HALT"; assert not check_kill_switch(p); p.touch(); assert check_kill_switch(p)
def test_three_loss_halt_expires_after_24_hours():
    class J:
        def metrics(self): return {"consecutive_losses":3,"consecutive_loss_last_utc":"2026-01-01T00:00:00+00:00"}
    j=J()
    assert not check_consecutive_losses(j,datetime(2026,1,1,23,59,tzinfo=timezone.utc))
    assert check_consecutive_losses(j,datetime(2026,1,2,0,0,tzinfo=timezone.utc))
