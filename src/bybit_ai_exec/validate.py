"""Read-only pre-trade instrument, price and notional validation."""
from decimal import Decimal
class ValidationError(ValueError):
    def __init__(self,field,message): self.field=field; super().__init__(f"{field}: {message}")
def _d(v):
    try: return Decimal(str(v))
    except Exception: raise ValidationError("numeric","invalid numeric value") from None
def _multiple(value,step): return step>0 and value%step==0
def validate_order(client,category,symbol,side,qty,price,equity,post_only=True,*,stop=None,target=None,tpsl_mode=None):
    if side not in ("Buy","Sell"): raise ValidationError("side","must be Buy or Sell")
    if category=="spot" and tpsl_mode is not None:
        raise ValidationError("tpsl","spot uses TP/SL order fields without tpslMode")
    inst=client.call("GET","/v5/market/instruments-info",{"category":category,"symbol":symbol},private=False)["result"]["list"]
    ticks=client.call("GET","/v5/market/tickers",{"category":category,"symbol":symbol},private=False)["result"]["list"]
    if not inst or not ticks: raise ValidationError("instrument","instrument or ticker unavailable")
    info,ticker=inst[0],ticks[0]; q,p,eq=map(_d,(qty,price,equity))
    lot=info.get("lotSizeFilter",{}); pricef=info.get("priceFilter",{})
    if category=="spot":
        step=_d(lot.get("basePrecision",lot.get("qtyStep","0")))
        minimum=_d(lot.get("minOrderQty",step)); min_notional=_d(lot.get("minOrderAmt",lot.get("minNotionalValue","0")))
    else:
        step=_d(lot.get("qtyStep","0")); minimum=_d(lot.get("minOrderQty","0")); min_notional=_d(lot.get("minNotionalValue","0"))
    tick=_d(pricef.get("tickSize","0"))
    if q<minimum: raise ValidationError("qty",f"{q} is below minOrderQty {minimum}")
    if not _multiple(q,step): raise ValidationError("qty",f"{q} is not a multiple of qtyStep {step}")
    if p<=0 or not _multiple(p,tick): raise ValidationError("price",f"{p} is not a positive tickSize multiple ({tick})")
    notional=q*p
    if notional<min_notional: raise ValidationError("notional",f"{notional} is below minimum {min_notional}")
    if eq<=0: raise ValidationError("equity","must be positive")
    if notional>eq: raise ValidationError("notional","exceeds 100% of equity")
    warnings=[]
    if notional>eq*Decimal("0.20"): warnings.append("notional exceeds 20% of equity")
    if post_only:
        bid,ask=_d(ticker.get("bid1Price","0")),_d(ticker.get("ask1Price","0"))
        if side=="Buy" and p>bid: raise ValidationError("price","PostOnly Buy price exceeds bid1Price")
        if side=="Sell" and p<ask: raise ValidationError("price","PostOnly Sell price is below ask1Price")
    return {"notional":notional,"warnings":warnings,"instrument":info,"ticker":ticker}
