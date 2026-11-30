from bybit_ai_exec.journal import Journal
def test_journal_metrics(tmp_path):
    j=Journal(tmp_path/"t.db")
    for pnl in (10,-5,-4,-3):
        i=j.open_trade(symbol="BTCUSDT",category="linear",side="Buy",qty="1",entry="100",stop="90",target="120",risk_usd=10)
        j.close_trade(i,exit=100+pnl,pnl_usd=pnl)
    m=j.metrics()
    assert m["trades"]==4 and m["consecutive_losses"]==3 and m["win_rate"]==.25
def test_order_link_id_persisted_and_unique(tmp_path):
    j=Journal(tmp_path/"linked.db")
    args=dict(symbol="BTCUSDT",category="linear",side="Buy",qty="1",entry="100",stop="90",target="120",risk_usd=10)
    trade_id=j.open_trade(**args,order_link_id="aiexec-20260101T000000000Z-abcd1234")
    assert j.get_by_order_link_id("aiexec-20260101T000000000Z-abcd1234")[0]==trade_id
    import pytest
    with pytest.raises(Exception): j.open_trade(**args,order_link_id="aiexec-20260101T000000000Z-abcd1234")
