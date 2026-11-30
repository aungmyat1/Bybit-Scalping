"""Pure, fail-closed risk calculations."""
from decimal import Decimal, ROUND_FLOOR
from pathlib import Path
from datetime import datetime, timedelta, timezone
MAX_RISK_PCT=Decimal("1.0")
MAX_DAILY_LOSS_PCT=Decimal("3.0")
MAX_OPEN_POSITIONS=1
MAX_LEVERAGE=10
MAX_CONSEC_LOSSES=3
class RiskError(ValueError): pass
def _d(x):
    try: return Decimal(str(x))
    except Exception: raise RiskError("invalid numeric input") from None
def size(equity,risk_pct,entry,stop,qty_step,min_qty):
    equity,pct,entry,stop,step,minimum=map(_d,(equity,risk_pct,entry,stop,qty_step,min_qty))
    if equity<=0 or pct<=0 or pct>MAX_RISK_PCT or entry<=0 or stop<=0 or step<=0 or minimum<=0: raise RiskError("invalid equity, risk, price, or quantity constraint")
    dist=abs(entry-stop)
    if not dist: raise RiskError("entry and stop must differ")
    raw=equity*pct/100/dist; qty=(raw/step).to_integral_value(rounding=ROUND_FLOOR)*step; qty=max(minimum,qty); actual=qty*dist
    if actual>equity*MAX_RISK_PCT/100: raise RiskError("min lot exceeds budget")
    return qty,actual
def check_daily_loss(realized_pnl_today,equity):
    equity,pnl=_d(equity),_d(realized_pnl_today)
    if equity<=0: raise RiskError("equity must be positive")
    return pnl>-(equity*MAX_DAILY_LOSS_PCT/100)
def check_kill_switch(path): return Path(path).exists()
def check_open_positions(open_positions):
    try: return len(open_positions) < MAX_OPEN_POSITIONS
    except Exception: return False
def check_consecutive_losses(journal, now=None):
    metrics=journal.metrics()
    count=metrics["consecutive_losses"]
    if count<MAX_CONSEC_LOSSES: return True
    last=metrics.get("consecutive_loss_last_utc")
    if not last: return False
    try:
        loss_time=datetime.fromisoformat(last.replace("Z","+00:00"))
        current=now or datetime.now(timezone.utc)
        return current >= loss_time + timedelta(hours=24)
    except (ValueError, TypeError):
        return False
def assert_leverage(leverage):
    if _d(leverage)<=0 or _d(leverage)>MAX_LEVERAGE: raise RiskError("leverage exceeds 10x isolated limit")
