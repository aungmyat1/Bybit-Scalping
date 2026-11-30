import pytest
from bybit_ai_exec.validate import validate_order,ValidationError
class Client:
    def call(self,method,path,params,private=False):
        if path.endswith("instruments-info"):
            return {"result":{"list":[{"lotSizeFilter":{"qtyStep":"0.001","minOrderQty":"0.001","minNotionalValue":"5"},"priceFilter":{"tickSize":"0.1"}}]}}
        return {"result":{"list":[{"bid1Price":"100","ask1Price":"101"}]}}
def test_qty_below_minimum():
    with pytest.raises(ValidationError,match="minOrderQty"): validate_order(Client(),"linear","BTCUSDT","Buy",".0001",100,100)
def test_notional_too_small():
    with pytest.raises(ValidationError,match="below minimum"): validate_order(Client(),"linear","BTCUSDT","Buy",".001",100,100)
def test_postonly_buy_above_bid():
    with pytest.raises(ValidationError,match="exceeds bid"): validate_order(Client(),"linear","BTCUSDT","Buy",".1","100.1",1000)
def test_warning_at_twenty_percent():
    result=validate_order(Client(),"linear","BTCUSDT","Buy",".21",100,100)
    assert result["warnings"]
def test_spot_tp_sl_supported_but_tpsl_mode_rejected():
    assert validate_order(Client(),"spot","BTCUSDT","Buy",".01",1000,100,post_only=False,stop=900,target=1200)
    with pytest.raises(ValidationError,match="spot uses TP/SL"):
        validate_order(Client(),"spot","BTCUSDT","Buy",".01",1000,100,post_only=False,stop=900,target=1200,tpsl_mode="Full")
