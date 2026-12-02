"""Seven-stage workflow. Strategy checks are injected and must pass closed."""
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import IntEnum
from .sizing import assert_leverage
from .transport import _validate_link_id, make_order_link_id
class WorkflowError(RuntimeError): pass
class Stage(IntEnum):
    SESSION_PREP=1; BIAS_LEVELS=2; SETUP_TRIGGER=3; RISK_SIZING=4; EXECUTION=5; MANAGEMENT=6; JOURNAL=7
@dataclass(frozen=True)
class OrderPlan:
    symbol:str; category:str; side:str; qty:str; price:str; stop:str; target:str; equity:str
    leverage:int=1; order_link_id:str|None=None; created_utc:datetime|None=None
    # The reason code and notes the journal row carries. A plumbing card sets
    # these so the trade is identifiable as plumbing from the journal alone,
    # rather than by trusting a naming convention.
    reason:str=""; notes:str=""
    def __post_init__(self):
        created=self.created_utc or datetime.now(timezone.utc)
        if created.tzinfo is None: raise ValueError("created_utc must be timezone-aware")
        object.__setattr__(self,"created_utc",created.astimezone(timezone.utc))
        if self.order_link_id is None:
            fields={k:getattr(self,k) for k in ("symbol","category","side","qty","price","stop","target","equity","leverage")}
            object.__setattr__(self,"order_link_id",make_order_link_id(self.created_utc,fields))
        else: _validate_link_id(self.order_link_id)
DRY_RUN_LABEL="[DRY RUN - no order will be sent]"
UNRESOLVED_LABEL="[ENVIRONMENT UNRESOLVED - target account unknown]"
def environment_label(environment=None,dry_run=False):
    """The card's first line, from the resolved environment (T-F4).

    Never a hard-coded account: DEMO, DRY RUN, or a loud MAINNET warning when
    environment.py resolved mainnet. No environment means UNRESOLVED, never a
    guess in either direction.
    """
    name=getattr(environment,"name",None)
    if name=="mainnet": env_part="[MAINNET - WARNING: REAL FUNDS, LIVE ACCOUNT]"
    elif name=="demo": env_part="[DEMO]"
    elif name is None: env_part=UNRESOLVED_LABEL
    else: env_part=f"[UNKNOWN ENVIRONMENT {name!r}]"
    return f"{DRY_RUN_LABEL} {env_part}" if dry_run else env_part
def confirmation_card(plan,notional,environment=None,dry_run=False):
    warning=""
    if Decimal(str(notional))>Decimal(str(plan.equity))*Decimal(".20") or Decimal(str(notional))>10000:
        warning="\nWARNING: estimated value exceeds 20% of equity or $10,000"
    return (f"{environment_label(environment,dry_run)}\nSymbol: {plan.symbol}\nCategory: {plan.category}\nDirection: {plan.side}\nQty: {plan.qty}"
            f"\nPrice: {plan.price}\nEstimated value: {notional}\nTP: {plan.target}\nSL: {plan.stop}"
            f"\nOrderLinkId: {plan.order_link_id}{warning}")
class Workflow:
    # Set by a drill to run code in the window between exchange accept and
    # journal write. None in normal operation.
    after_accept_hook = None

    def __init__(self,client,journal,session_check,bias_check,setup_check,risk_check,validator,
                 final_risk_checks=None):
        self.client,self.journal=client,journal
        self.session_check,self.bias_check,self.setup_check=session_check,bias_check,setup_check
        self.risk_check,self.validator=risk_check,validator; self.stage=0
        self.final_risk_checks=final_risk_checks
    def _stage(self,stage,fn,*args):
        if int(stage)!=self.stage+1: raise WorkflowError("stage ordering violation")
        result=fn(*args)
        if result is False: raise WorkflowError(f"{stage.name} did not pass")
        self.stage+=1; return result
    def prepare(self,plan,max_leverage=None,environment=None):
        if not plan.stop or not plan.target: raise WorkflowError("both stop loss and take profit are required")
        # The configured cap, not the module default: a limit that is declared
        # in limits.py and never passed here is a limit that does not exist.
        assert_leverage(plan.leverage,max_leverage)
        if plan.category in ("linear","inverse"):
            if self.client.verify_margin_mode(plan.symbol,plan.category) is not True:
                raise WorkflowError("isolated margin could not be verified")
        for stage,fn in ((Stage.SESSION_PREP,self.session_check),(Stage.BIAS_LEVELS,self.bias_check),
                         (Stage.SETUP_TRIGGER,self.setup_check),(Stage.RISK_SIZING,self.risk_check)):
            self._stage(stage,fn,plan)
        notional=Decimal(str(plan.qty))*Decimal(str(plan.price))
        card=confirmation_card(plan,notional,environment)
        self.stage=Stage.EXECUTION-1
        return card
    def execute(self,plan,confirmation):
        if self.stage!=Stage.EXECUTION-1: raise WorkflowError("prepare stages must pass first")
        if not isinstance(confirmation,str) or confirmation!="CONFIRM":
            raise WorkflowError('human confirmation must be exactly "CONFIRM"')
        if not isinstance(self.final_risk_checks,(tuple,list)) or len(self.final_risk_checks)!=3 or not all(callable(c) for c in self.final_risk_checks):
            raise WorkflowError("final kill-switch, daily-loss, and open-position checks are required")
        validation=self.validator(plan)
        if validation is False: raise WorkflowError("instrument validation did not pass")
        read_cache={}
        def read_once(name,fetch):
            key=(name,plan.category,plan.symbol)
            if key not in read_cache: read_cache[key]=fetch()
            return read_cache[key]
        if plan.category in ("linear","inverse"):
            if read_once("margin",lambda:self.client.verify_margin_mode(plan.symbol,plan.category)) is not True:
                raise WorkflowError("isolated margin could not be verified at submission")
            position_idx=read_once("position_mode",lambda:self.client.detect_position_mode(plan.category,plan.symbol))
            position_idx=1 if position_idx==1 and plan.side=="Buy" else 2 if position_idx==1 and plan.side=="Sell" else 0
        else: position_idx=None
        params={"category":plan.category,"symbol":plan.symbol,"side":plan.side,"orderType":"Limit","qty":plan.qty,
                "price":plan.price,"timeInForce":"PostOnly","orderLinkId":plan.order_link_id}
        if position_idx is not None: params["positionIdx"]=position_idx
        if plan.category in ("linear","inverse"):
            # slTriggerBy defaults to LastPrice on Bybit, which stops out on a
            # single-exchange wick. MarkPrice is the documented choice for a
            # hard stop. Take-profit keeps LastPrice so a micro-spike fills it.
            # tpslMode Full only supports slOrderType Market.
            params.update({"tpslMode":"Full","stopLoss":plan.stop,"takeProfit":plan.target,
                           "slTriggerBy":"MarkPrice","tpTriggerBy":"LastPrice",
                           "slOrderType":"Market","tpOrderType":"Market"})
        elif plan.category=="spot":
            # Bybit documents spot limit TP/SL directly; tpslMode is not a spot parameter.
            params.update({"stopLoss":plan.stop,"takeProfit":plan.target,
                           "tpOrderType":"Market","slOrderType":"Market"})
        else: raise WorkflowError("unsupported order category")
        for check in self.final_risk_checks:
            # Fail closed: only an explicit True passes. A callback that returns
            # None, or raises, must not be read as "no objection" â€” that is how
            # a kill switch silently stops being a kill switch.
            try:
                verdict=check(plan)
            except Exception as exc:
                raise WorkflowError(f"final risk re-check raised: {exc}") from None
            if verdict is not True:
                raise WorkflowError(f"final risk re-check did not pass (returned {verdict!r})")
        # The capability is minted here, after every gate above has passed and
        # after the literal CONFIRM was checked at the top of this method. It is
        # bound to this exact payload, so it cannot authorise a different order,
        # and it is short-lived, so it cannot be replayed later.
        from .capability import mint
        capability = mint(params)
        result=self.client.call("POST","/v5/order/create",params,private=True,
                                capability=capability)
        # The dangerous window: the exchange has accepted the order and the
        # journal has not recorded it yet. A crash here leaves unmanaged
        # exposure, and it is the only window where that is possible. The hook
        # exists so a drill can kill the process exactly here rather than
        # somewhere convenient.
        hook = getattr(self, "after_accept_hook", None)
        if callable(hook):
            hook(plan)

        # The journal write is not optional. An order that reaches the exchange
        # without a local record becomes an orphan to reconcile and preflight,
        # and "excluded from edge statistics" means nothing if nothing was
        # recorded. A missing journal is therefore a refusal, not a skip.
        if self.journal is None:
            raise WorkflowError(
                "order accepted but no journal was supplied; an unrecorded "
                f"order becomes an orphan. Reconcile orderLinkId "
                f"{plan.order_link_id} before continuing")
        try:
            risk_usd=Decimal(str(plan.qty))*abs(Decimal(str(plan.price))-Decimal(str(plan.stop)))
            self.journal.open_trade(symbol=plan.symbol,category=plan.category,side=plan.side,qty=plan.qty,
                entry=plan.price,stop=plan.stop,target=plan.target,risk_usd=risk_usd,
                reason=getattr(plan, "reason", "") or "order accepted",
                notes=getattr(plan, "notes", "") or "",
                order_link_id=plan.order_link_id)
        except Exception as exc:
            raise WorkflowError(f"order accepted; journal write failed; reconcile orderLinkId {plan.order_link_id}: {exc}") from None
        self.stage=Stage.EXECUTION
        return result
    def management(self,callback,*args): return self._stage(Stage.MANAGEMENT,callback,*args)
    def journal_trade(self,callback,*args): return self._stage(Stage.JOURNAL,callback,*args)
