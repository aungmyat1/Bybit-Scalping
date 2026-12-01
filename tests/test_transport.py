import json
import pytest
from bybit_ai_exec.transport import BybitTransport,TransportError,POST_ALLOWLIST
class Response:
    def __init__(self,obj): self.obj=obj
    def __enter__(self): return self
    def __exit__(self,*a): pass
    def read(self): return json.dumps(self.obj).encode()
class Signer:
    @staticmethod
    def sign_request(*a): return "signature"
def client(responses,sleep=lambda _:None,clock=lambda:1700000000):
    t=BybitTransport("key","unused.pem",opener=lambda *a,**k:Response(responses.pop(0)),sleep=sleep,clock=clock,random_uniform=lambda a,b:.5)
    t.signer=Signer(); return t
def test_param_string_ordering():
    assert BybitTransport.param_string("GET",{"symbol":"BTCUSDT","category":"linear"})=="category=linear&symbol=BTCUSDT"
    assert BybitTransport.param_string("POST",{"a":1,"b":"x"})=='{"a":1,"b":"x"}'
def test_10006_retry():
    sleeps=[]; t=client([{"retCode":10006,"retMsg":"slow"},{"retCode":0,"result":{}}],sleeps.append)
    assert t.call("GET","/v5/market/time",private=False)["retCode"]==0
    assert .5 in sleeps
def test_clock_drift_fails():
    t=client([{"retCode":0,"result":{"timeNano":str(1700000010000000000)}}])
    with pytest.raises(TransportError,match="offset"): t.check_clock()
def test_posts_restricted():
    t=client([])
    with pytest.raises(ValueError): t.call("POST","/v5/order/cancel-all",{})
    assert POST_ALLOWLIST=={"/v5/order/create","/v5/order/cancel","/v5/position/set-leverage","/v5/position/switch-isolated"}
    for path in POST_ALLOWLIST:
        t=client([{"retCode":0,"result":{}}])
        params={"category":"linear","symbol":"BTCUSDT"}
        if path=="/v5/order/cancel": params["orderLinkId"]="client-id"
        elif path=="/v5/order/create": params["orderLinkId"]="client-id"
        # Order creation requires a capability minted after a human CONFIRM.
        # The allowlist test supplies one so it tests the allowlist rather than
        # the capability gate, which has its own tests.
        capability = None
        if path=="/v5/order/create":
            from bybit_ai_exec.capability import mint
            capability = mint(params)
        assert t.call("POST",path,params,capability=capability)["retCode"]==0
def test_cancel_by_exact_order_link_id():
    t=client([{"retCode":0,"result":{"orderId":"abc"}}])
    t.cancel_order("aiexec-20260101T000000000Z-abcd1234","linear","BTCUSDT")
    assert t
    t=client([])
    with pytest.raises(ValueError,match="exactly"):
        t.call("POST","/v5/order/cancel",{"category":"linear","symbol":"BTCUSDT","orderId":"exchange-id"})
def test_lookup_filters_by_order_link_id():
    t=client([]); seen=[]
    t.call=lambda *args,**kwargs: seen.append((args,kwargs)) or {"retCode":0}
    t.get_order_by_link_id("client-id")
    assert seen[0][0][1]=="/v5/order/realtime"
    assert seen[0][0][2]=={"category":"linear","orderLinkId":"client-id"}
def test_close_requires_confirmation_and_reduce_only():
    t=client([{"retCode":0,"result":{"list":[{"positionIdx":0}] }},{"retCode":0,"result":{}}])
    with pytest.raises(ValueError): t.close_position("BTCUSDT","Buy","0.1","yes")
    t.close_position("BTCUSDT","Buy","0.1","CONFIRM")
def test_position_mode_detection():
    t=client([{"retCode":0,"result":{"list":[{"positionIdx":1},{"positionIdx":2}]}}])
    assert t.detect_position_mode("linear","BTCUSDT")==1
def test_margin_mode_uses_position_then_account_info():
    t=client([{"retCode":0,"result":{"list":[{"symbol":"BTCUSDT","tradeMode":0}]}},
              {"retCode":0,"result":{"marginMode":"ISOLATED_MARGIN"}}])
    assert t.verify_margin_mode("BTCUSDT")
def test_set_isolated_is_caller_invoked_and_rechecks():
    t=object.__new__(BybitTransport); calls=[]
    t.call=lambda method,path,params=None,private=True: calls.append((method,path,params)) or {"retCode":0,"result":{"unifiedMarginStatus":3}}
    t.verify_margin_mode=lambda symbol,category: True
    result=t.set_isolated("BTCUSDT",5)
    assert result["verified"]
    assert [c[1] for c in calls]==["/v5/account/info","/v5/position/switch-isolated","/v5/position/set-leverage"]
def test_uta2_skips_switch_isolated():
    t=object.__new__(BybitTransport); calls=[]
    def call(method,path,params=None,private=True,capability=None):
        calls.append(path)
        return {"retCode":0,"result":{"unifiedMarginStatus":5}}
    t.call=call; t.verify_margin_mode=lambda symbol,category: True
    result=t.set_isolated("BTCUSDT",5)
    assert result["unifiedMarginStatus"]==5
    assert calls==["/v5/account/info","/v5/position/set-leverage"]
def test_close_position_journals_loss_from_confirmed_fill(tmp_path):
    from bybit_ai_exec.journal import Journal
    journal=Journal(tmp_path/"close.db")
    trade_id=journal.open_trade(symbol="BTCUSDT",category="linear",side="Buy",qty="1",
        entry="100",stop="90",target="120",risk_usd=10,order_link_id="open-link")
    t=object.__new__(BybitTransport); sent={}
    t.detect_position_mode=lambda category,symbol: 0
    def call(method,path,params=None,private=True,capability=None):
        if path=="/v5/order/create":
            sent.update(params)
            return {"retCode":0,"result":{"orderLinkId":params["orderLinkId"]}}
        return {"retCode":0}
    t.call=call
    t.get_order_by_link_id=lambda link,category,symbol: {
        "retCode":0,"result":{"list":[{"orderLinkId":link,"orderStatus":"Filled","avgPrice":"90","cumExecQty":"1"}]}}
    t.close_position("BTCUSDT","Buy","1","CONFIRM",journal=journal,trade_id=trade_id,
                     reason="stop exit",mistake_tag="none")
    metrics=journal.metrics()
    assert metrics["trades"]==1 and metrics["consecutive_losses"]==1
    assert journal.get_trade(trade_id)["pnl_usd"]==-10
    assert sent["reduceOnly"] is True and sent["side"]=="Sell"
def test_close_journal_failure_reports_reconciliation_link():
    class BrokenJournal:
        def get_trade(self,trade_id):
            return {"id":trade_id,"closed_utc":None,"side":"Buy","qty":"1","entry":"100"}
        def close_trade(self,*a,**kw): raise OSError("disk unavailable")
    t=object.__new__(BybitTransport); sent={}
    t.detect_position_mode=lambda *a:0
    def call(method,path,params=None,private=True,capability=None):
        if path=="/v5/order/create": sent.update(params)
        return {"retCode":0,"result":{"avgPrice":"90","orderStatus":"Filled","cumExecQty":"1"}}
    t.call=call
    with pytest.raises(RuntimeError,match="journal reconciliation required") as exc:
        t.close_position("BTCUSDT","Buy","1","CONFIRM",journal=BrokenJournal(),trade_id=1)
    assert sent["orderLinkId"] in str(exc.value)


# -- timeout after submit, then lookup by orderLinkId ---------------------


def test_a_lost_response_is_recovered_by_looking_up_the_order_link_id():
    """The system's own timeout-and-lookup path, not the exchange's dedupe.

    The earlier lifecycle scenario resent the same orderLinkId and observed
    retCode=110072, which proves the exchange dedupes. It does not exercise
    this code: a close whose response is lost must look the order up by
    orderLinkId and reconcile the journal from the lookup, rather than
    assuming the close failed or succeeded.
    """
    from decimal import Decimal

    from bybit_ai_exec.journal import Journal
    import tempfile
    from pathlib import Path

    journal = Journal(Path(tempfile.mkdtemp()) / "timeout.db")
    trade_id = journal.open_trade(
        symbol="BTCUSDT", category="linear", side="Buy", qty="0.008",
        entry="61000", stop="60400", target="62300", risk_usd="4.92",
        order_link_id="aiexec-open")

    t = object.__new__(BybitTransport)
    calls = []

    def fake_call(method, path, params=None, private=True, capability=None):
        calls.append((method, path))
        if path == "/v5/order/create":
            # The order reached the exchange, but the response is empty: the
            # shape a lost or truncated response takes.
            return {"retCode": 0, "result": {}}
        if path == "/v5/order/realtime":
            return {"retCode": 0, "result": {"list": [{
                "orderLinkId": params["orderLinkId"], "orderStatus": "Filled",
                "avgPrice": "61500", "cumExecQty": "0.008"}]}}
        return {"retCode": 0, "result": {}}

    t.call = fake_call
    t.detect_position_mode = lambda category, symbol: 0

    t.close_position("BTCUSDT", "Buy", "0.008", "CONFIRM", journal=journal,
                     trade_id=trade_id)

    # The lookup happened, and the journal was reconciled from it.
    assert ("GET", "/v5/order/realtime") in calls
    row = journal.get_trade(trade_id)
    assert row["closed_utc"] is not None
    assert Decimal(str(row["exit"])) == Decimal("61500")


def test_a_close_that_cannot_be_confirmed_raises_rather_than_guessing():
    """An unconfirmed close must not be recorded as a fill."""
    from bybit_ai_exec.journal import Journal
    import tempfile
    from pathlib import Path

    journal = Journal(Path(tempfile.mkdtemp()) / "unconfirmed.db")
    trade_id = journal.open_trade(
        symbol="BTCUSDT", category="linear", side="Buy", qty="0.008",
        entry="61000", stop="60400", target="62300", risk_usd="4.92",
        order_link_id="aiexec-open2")

    t = object.__new__(BybitTransport)
    t.call = lambda method, path, params=None, private=True, capability=None: {
        "retCode": 0, "result": {}}
    t.detect_position_mode = lambda category, symbol: 0

    with pytest.raises(RuntimeError, match="reconciliation required"):
        t.close_position("BTCUSDT", "Buy", "0.008", "CONFIRM",
                         journal=journal, trade_id=trade_id)
    # The trade is still open: an unconfirmed close is not a close.
    assert journal.get_trade(trade_id)["closed_utc"] is None


# -- partial fill: position size differs from order size ------------------


def test_a_partial_fill_is_not_treated_as_a_full_fill():
    """The likely bug: a position smaller than the order it came from.

    `_confirmed_fill` requires `cumExecQty >= requested_qty` before it returns
    a price. A partial fill therefore returns None, which is the correct
    answer: the close is not complete, and recording it as one would leave the
    journal claiming a flat position while the exchange still holds some.
    """
    from decimal import Decimal

    response = {"retCode": 0, "result": {"list": [{
        "orderLinkId": "aiexec-partial", "orderStatus": "PartiallyFilled",
        "avgPrice": "61500", "cumExecQty": "0.003"}]}}
    assert BybitTransport._confirmed_fill(
        response, "aiexec-partial", Decimal("0.008")) is None


def test_a_full_fill_is_recognised():
    from decimal import Decimal

    response = {"retCode": 0, "result": {"list": [{
        "orderLinkId": "aiexec-full", "orderStatus": "Filled",
        "avgPrice": "61500", "cumExecQty": "0.008"}]}}
    assert BybitTransport._confirmed_fill(
        response, "aiexec-full", Decimal("0.008")) == Decimal("61500")


def test_a_fill_for_a_different_order_is_ignored():
    """A lookup can return several orders; only the matching one counts."""
    from decimal import Decimal

    response = {"retCode": 0, "result": {"list": [{
        "orderLinkId": "aiexec-other", "orderStatus": "Filled",
        "avgPrice": "61500", "cumExecQty": "0.008"}]}}
    assert BybitTransport._confirmed_fill(
        response, "aiexec-mine", Decimal("0.008")) is None


def test_a_partial_fill_leaves_the_journal_trade_open():
    """A partial close must not close the journal trade.

    This is the failure the reviewer named: position size differing from order
    size. If the journal closes on a partial fill, the local record says flat
    while the exchange still holds exposure - an orphan created by the code
    that was supposed to prevent one.
    """
    from decimal import Decimal
    import tempfile
    from pathlib import Path

    from bybit_ai_exec.journal import Journal

    journal = Journal(Path(tempfile.mkdtemp()) / "partial.db")
    trade_id = journal.open_trade(
        symbol="BTCUSDT", category="linear", side="Buy", qty="0.008",
        entry="61000", stop="60400", target="62300", risk_usd="4.92",
        order_link_id="aiexec-open3")

    t = object.__new__(BybitTransport)
    t.call = lambda method, path, params=None, private=True, capability=None: {
        "retCode": 0, "result": {"list": [{
            "orderLinkId": params.get("orderLinkId", ""),
            "orderStatus": "PartiallyFilled", "avgPrice": "61500",
            "cumExecQty": "0.003"}]}}
    t.detect_position_mode = lambda category, symbol: 0

    with pytest.raises(RuntimeError, match="reconciliation required"):
        t.close_position("BTCUSDT", "Buy", "0.008", "CONFIRM",
                         journal=journal, trade_id=trade_id)
    assert journal.get_trade(trade_id)["closed_utc"] is None
