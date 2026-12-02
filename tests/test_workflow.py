import pytest
from datetime import datetime,timezone
from bybit_ai_exec.workflow import *
class Client:
    def __init__(self,isolated=True,position_mode=0): self.calls=[]; self.isolated=isolated; self.position_mode=position_mode; self.margin_reads=0; self.mode_reads=0
    def call(self,*args,**kwargs): self.calls.append((args,kwargs)); return {"retCode":0}
    def verify_margin_mode(self,*args): self.margin_reads+=1; return self.isolated
    def detect_position_mode(self,*args): self.mode_reads+=1; return self.position_mode
def passing(_): return True
def validator(_): return {"notional":10}
def plan(**kw):
    fields={"symbol":"BTCUSDT","category":"linear","side":"Buy","qty":".001","price":"100","stop":"90","target":"120","equity":"100"}
    fields.update(kw); return OrderPlan(**fields)
def _journal():
    """A real journal. The workflow now refuses to submit without one.

    An order that reaches the exchange with no local record becomes an orphan,
    so a missing journal is a refusal rather than a skip. Tests that used to
    pass None were exercising a path that no longer exists.
    """
    import tempfile
    from pathlib import Path

    from bybit_ai_exec.journal import Journal
    return Journal(Path(tempfile.mkdtemp()) / "workflow.db")


journal = _journal()


def final_checks(): return (passing,passing,passing)
def make():
    c=Client(); w=Workflow(c,journal,passing,passing,passing,passing,validator,final_checks()); return c,w
def test_confirmation_exact_and_protected_order():
    c,w=make(); w.prepare(plan())
    with pytest.raises(WorkflowError): w.execute(plan(),"CONFIRM and buy ETH")
    with pytest.raises(WorkflowError): w.execute(plan(),"cOnFiRm")
    w.execute(plan(),"CONFIRM")
    assert c.calls[0][0][1]=="/v5/order/create"
    assert c.calls[0][0][2]["stopLoss"]=="90" and c.calls[0][0][2]["takeProfit"]=="120"
    assert c.calls[0][0][2]["orderLinkId"].startswith("aiexec-")
def test_missing_sl_tp():
    _,w=make(); p=plan(stop="")
    with pytest.raises(WorkflowError,match="stop loss"): w.prepare(p)
def test_stage_order_enforced():
    _,w=make()
    with pytest.raises(WorkflowError,match="prepare stages"): w.execute(plan(),"CONFIRM")
def test_confirmation_rejects_whitespace():
    _,w=make(); w.prepare(plan())
    with pytest.raises(WorkflowError): w.execute(plan()," CONFIRM ")
def test_card_precedes_validator():
    order=[]
    w=Workflow(Client(),journal,passing,passing,passing,passing,lambda p: order.append("validated") or {"notional":10},final_checks())
    card=w.prepare(plan())
    assert "[ENVIRONMENT UNRESOLVED" in card and order==[]
    w.execute(plan(),"CONFIRM")
    assert order==["validated"]
def test_false_validator_blocks_execution():
    c=Client(); w=Workflow(c,journal,passing,passing,passing,passing,lambda _:False,final_checks())
    p=plan(); w.prepare(p)
    with pytest.raises(WorkflowError,match="instrument validation"): w.execute(p,"CONFIRM")
    assert not c.calls
def test_card_warning():
    assert "WARNING" in confirmation_card(plan(),21)
def test_cross_margin_fails_prepare():
    c=Client(isolated=False); w=Workflow(c,journal,passing,passing,passing,passing,validator,final_checks())
    with pytest.raises(Exception,match="not verifiably isolated|could not be verified"): w.prepare(plan())
def test_hedge_mode_payload_position_idx():
    c=Client(position_mode=1); w=Workflow(c,journal,passing,passing,passing,passing,validator,final_checks())
    p=plan(); w.prepare(p); w.execute(p,"CONFIRM")
    assert c.calls[0][0][2]["positionIdx"]==1
    c=Client(position_mode=1); w=Workflow(c,journal,passing,passing,passing,passing,validator,final_checks())
    p=OrderPlan("BTCUSDT","linear","Sell",".001","100","110","80","100")
    w.prepare(p); w.execute(p,"CONFIRM")
    assert c.calls[0][0][2]["positionIdx"]==2
def test_margin_and_position_reads_once_per_execute():
    c,w=make(); p=plan(); w.prepare(p)
    before=c.margin_reads
    w.execute(p,"CONFIRM")
    assert c.margin_reads==before+1 and c.mode_reads==1
def test_spot_tp_sl_omits_tpsl_mode():
    c=Client(); p=OrderPlan("BTCUSDT","spot","Buy",".001","100","90","120","100")
    w=Workflow(c,journal,passing,passing,passing,passing,validator,final_checks())
    w.prepare(p); w.execute(p,"CONFIRM"); params=c.calls[0][0][2]
    assert set(params)=={"category","symbol","side","orderType","qty","price","timeInForce","orderLinkId",
                         "stopLoss","takeProfit","tpOrderType","slOrderType"}
    assert params["tpOrderType"]=="Market" and params["slOrderType"]=="Market"
def test_final_risk_recheck_blocks_post():
    c,w=make(); p=plan(); w.prepare(p)
    w.final_risk_checks=(passing,lambda _:False,passing)
    with pytest.raises(WorkflowError,match="final risk"): w.execute(p,"CONFIRM")
    assert not c.calls
def test_void_stage_check_passes():
    c=Client(); w=Workflow(c,journal,lambda _:None,lambda _:None,lambda _:None,lambda _:None,validator,final_checks())
    assert "[ENVIRONMENT UNRESOLVED" in w.prepare(plan())
def test_stable_plan_link_id_and_distinct_plan():
    now=datetime(2026,1,1,tzinfo=timezone.utc)
    a=OrderPlan("BTCUSDT","linear","Buy","1","100","90","120","100",created_utc=now)
    b=OrderPlan("BTCUSDT","linear","Buy","1","100","90","120","100",created_utc=now)
    c=OrderPlan("BTCUSDT","linear","Sell","1","100","110","80","100",created_utc=now)
    assert a.order_link_id==b.order_link_id and a.order_link_id!=c.order_link_id
    assert len(a.order_link_id)<=36
def test_successful_order_link_id_is_persisted(tmp_path):
    from bybit_ai_exec.journal import Journal
    p=plan(); journal=Journal(tmp_path/"workflow.db"); c=Client()
    w=Workflow(c,journal,passing,passing,passing,passing,validator,final_checks())
    w.prepare(p); w.execute(p,"CONFIRM")
    assert journal.get_by_order_link_id(p.order_link_id) is not None


def test_final_risk_recheck_fails_closed_on_none():
    # The audit found a callback returning None passed, because only an explicit
    # False was rejected. A kill switch that returns None must block the order.
    c,w=make(); p=plan(); w.prepare(p)
    w.final_risk_checks=(passing,lambda _:None,passing)
    with pytest.raises(WorkflowError,match="did not pass"): w.execute(p,"CONFIRM")
    assert not c.calls


def test_final_risk_recheck_fails_closed_on_a_truthy_non_true():
    # 1 is truthy but is not True. Only an explicit True may pass.
    c,w=make(); p=plan(); w.prepare(p)
    w.final_risk_checks=(passing,lambda _:1,passing)
    with pytest.raises(WorkflowError,match="did not pass"): w.execute(p,"CONFIRM")
    assert not c.calls


def test_final_risk_recheck_fails_closed_when_a_check_raises():
    c,w=make(); p=plan(); w.prepare(p)
    def boom(_): raise RuntimeError("kill switch unreadable")
    w.final_risk_checks=(passing,boom,passing)
    with pytest.raises(WorkflowError,match="raised"): w.execute(p,"CONFIRM")
    assert not c.calls


def test_linear_order_sets_mark_price_stop_trigger():
    # Bybit defaults slTriggerBy to LastPrice, which stops out on a wick.
    c=Client(); p=OrderPlan("BTCUSDT","linear","Buy","1","100","90","120","100")
    w=Workflow(c,journal,passing,passing,passing,passing,validator,final_checks())
    w.prepare(p); w.execute(p,"CONFIRM"); params=c.calls[0][0][2]
    assert params["slTriggerBy"]=="MarkPrice"
    assert params["tpTriggerBy"]=="LastPrice"


# -- the dangerous window -------------------------------------------------


def test_the_after_accept_hook_runs_between_accept_and_journal():
    """The only window where a crash leaves unmanaged exposure.

    The hook exists so a drill can kill the process exactly there. This asserts
    the ordering: the hook runs after the exchange call and before the journal
    write, so a kill inside it leaves an order on the exchange with no local
    record - the orphan case.
    """
    order = []
    c = Client()
    w = Workflow(c, journal, passing, passing, passing, passing, validator,
                 final_checks())
    w.after_accept_hook = lambda plan: order.append("hook")
    original_open = journal.open_trade

    def tracked_open(**kwargs):
        order.append("journal")
        return original_open(**kwargs)

    journal.open_trade = tracked_open
    try:
        w.prepare(plan())
        w.execute(plan(), "CONFIRM")
    finally:
        journal.open_trade = original_open

    assert order == ["hook", "journal"]


def test_no_hook_means_no_extra_behaviour():
    """The hook is None in normal operation and must not change anything."""
    c = Client()
    w = Workflow(c, journal, passing, passing, passing, passing, validator,
                 final_checks())
    assert w.after_accept_hook is None
    w.prepare(plan())
    w.execute(plan(), "CONFIRM")
