"""Bybit V5 transport; RSA signing is delegated to the supplied signer.

The base URL is resolved from the environment and defaults to **demo**, not
mainnet. A verification run that silently reached mainnet would be the single
worst failure this project could have, so the unsafe value has to be asked for
explicitly rather than inherited by omission.
"""
from __future__ import annotations
import importlib.util, hmac, json, os, random, re, time
import hashlib
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

MAINNET_URL = "https://api.bybit.com"
DEMO_URL = "https://api-demo.bybit.com"
BASE_URL = DEMO_URL
USER_AGENT = "bybit-skill/1.7.13"
POST_ALLOWLIST = frozenset({
    "/v5/order/create", "/v5/order/cancel",
    "/v5/position/set-leverage", "/v5/position/switch-isolated",
})


class EndpointError(RuntimeError):
    pass


def resolve_base_url(env=None):
    """Pick the endpoint from `BYBIT_ENV`, defaulting to demo.

    `BYBIT_ENV` accepts `demo` or `mainnet`. Anything else raises rather than
    falling back, because a typo must not decide which account is traded.
    """
    env = os.environ if env is None else env
    raw = str(env.get("BYBIT_ENV", "demo")).strip().lower()
    if raw in ("demo", "testnet"):
        return DEMO_URL
    if raw in ("mainnet", "live", "prod"):
        return MAINNET_URL
    raise EndpointError(
        f"BYBIT_ENV={raw!r} is not one of demo/mainnet; refusing to guess")


def assert_demo_isolation(base_url, api_key):
    """Refuse a mainnet endpoint when the key looks like a demo key.

    Demo and mainnet keys are not interchangeable, so a mismatch means the
    configuration is wrong somewhere and the run must not proceed.
    """
    if base_url == MAINNET_URL and str(api_key).lower().startswith("demo"):
        raise EndpointError(
            "a demo API key is configured against the mainnet endpoint")
    return True

class TransportError(RuntimeError):
    def __init__(self, ret_code, ret_msg):
        self.ret_code, self.ret_msg = ret_code, ret_msg
        # Bybit may echo the signing origin string, which contains the API key.
        safe_msg = re.sub(r"origin_string\[[^\]]*\]", "origin_string[REDACTED]", str(ret_msg), flags=re.I)
        super().__init__(f"Bybit retCode={ret_code}: {safe_msg}")

def _signer():
    """The RSA signer, preferring the copy vendored in this repository.

    Source: the two-stage plan S1-5 and defect D8. The signer used to be loaded
    from `~/.copilot/skills/bybit-trading/rsa_signer.py`, outside the repo - a
    dependency that can change without a commit, disappear on another machine,
    or differ between the machine that ran the tests and the machine that placed
    the order.

    An explicit `BYBIT_RSA_SIGNER_PATH` still wins, so an operator with a pinned
    external signer can use it. The vendored copy is the default.
    """
    configured = os.getenv("BYBIT_RSA_SIGNER_PATH")
    if configured:
        path = Path(configured).expanduser()
        if not path.is_file():
            raise RuntimeError(
                f"BYBIT_RSA_SIGNER_PATH names {path}, which does not exist")
        spec = importlib.util.spec_from_file_location(
            "bybit_skill_rsa_signer", path)
        if spec is None or spec.loader is None:
            raise RuntimeError("cannot load the configured RSA signer")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    from . import rsa_signer
    return rsa_signer


def hmac_signature(secret, timestamp, api_key, recv_window, param_str):
    """Bybit V5 HMAC-SHA256 signature.

    The signed string is `timestamp + api_key + recv_window + param_str`, and
    the result is the hex digest. This is the scheme Bybit Demo Trading keys
    use; RSA keys use `X-BAPI-SIGN-TYPE: 2` instead.

    Kept as a module function so it can be tested against a known vector
    without constructing a transport.
    """
    if not secret:
        raise RuntimeError("an HMAC secret is required for HMAC signing")
    payload = f"{timestamp}{api_key}{recv_window}{param_str}".encode()
    return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def resolve_auth(env=None):
    """Decide which signing scheme the configured credentials imply.

    Returns `("rsa", private_key_path)` or `("hmac", secret)`. The choice is
    driven by which credential is present, not by a separate switch, because a
    switch that disagrees with the credential is a failure mode with no upside.

    Raises when both or neither are configured: an ambiguous configuration must
    not silently pick one.
    """
    env = os.environ if env is None else env
    secret = str(env.get("BYBIT_API_SECRET", "")).strip()
    key_path = str(env.get("BYBIT_API_PRIVATE_KEY_PATH", "")).strip()
    if secret and key_path:
        raise RuntimeError(
            "both BYBIT_API_SECRET and BYBIT_API_PRIVATE_KEY_PATH are set; "
            "configure exactly one signing scheme")
    if secret:
        return "hmac", secret
    if key_path:
        return "rsa", key_path
    raise RuntimeError(
        "no signing credential: set BYBIT_API_SECRET (HMAC) or "
        "BYBIT_API_PRIVATE_KEY_PATH (RSA)")

class BybitTransport:
    def __init__(self, api_key=None, private_key_path=None, recv_window=None, timeout=15,
                 opener=None, clock=time.time, sleep=time.sleep, random_uniform=random.uniform,
                 base_url=None, api_secret=None, auth=None):
        self.api_key = api_key or os.getenv("BYBIT_API_KEY", "")
        if not self.api_key: raise RuntimeError("BYBIT_API_KEY is required")
        self.base_url = base_url or resolve_base_url()
        assert_demo_isolation(self.base_url, self.api_key)
        # The signing scheme follows the credential that is present. An
        # explicit `auth` overrides it, which is what the tests use.
        if auth is None:
            if api_secret is not None or private_key_path is not None:
                if api_secret is not None:
                    auth = ("hmac", api_secret)
                else:
                    auth = ("rsa", private_key_path)
            else:
                auth = resolve_auth()
        self.auth_kind, self.auth_material = auth
        if self.auth_kind not in ("hmac", "rsa"):
            raise RuntimeError(f"unknown auth kind: {self.auth_kind!r}")
        self.private_key_path = self.auth_material if self.auth_kind == "rsa" else ""
        self.recv_window = int(recv_window or os.getenv("BYBIT_RECV_WINDOW", "5000"))
        self.timeout, self.opener, self.clock, self.sleep = timeout, opener or urlopen, clock, sleep
        self.random_uniform = random_uniform
        self._last_call, self._rate_errors, self._lock = 0.0, 0, Lock()
        self.clock_offset_ms = 0
        self.last_round_trip_ms = None
        self.signer = _signer() if self.auth_kind == "rsa" else None

    def _sign(self, timestamp, param_str):
        """Sign one request with whichever scheme the credentials imply."""
        if self.auth_kind == "hmac":
            return hmac_signature(self.auth_material, timestamp, self.api_key,
                                  str(self.recv_window), param_str), "2"
        return (self.signer.sign_request(timestamp, self.api_key,
                                         str(self.recv_window), param_str,
                                         self.private_key_path), "2")

    @staticmethod
    def param_string(method, params=None):
        params = params or {}
        if method.upper() == "GET":
            return urlencode(sorted((str(k), str(v)) for k,v in params.items() if v is not None))
        return json.dumps(params, separators=(",", ":"), ensure_ascii=False)

    def _pace(self, method):
        with self._lock:
            spacing = .1 if method == "GET" else .3
            wait = spacing - (self.clock() - self._last_call)
            if wait > 0: self.sleep(wait)
            self._last_call = self.clock()

    def call(self, method, path, params=None, *, private=True, timeout=None,
             capability=None):
        method = method.upper()
        if method not in {"GET", "POST"}: raise ValueError("only GET and POST are supported")
        if method == "POST" and path not in POST_ALLOWLIST: raise ValueError(f"POST path is not allowlisted: {path}")
        if method == "POST" and not private: raise ValueError("POST requires private signing")
        # Order creation requires a capability minted by submit() after a human
        # CONFIRM. Without this, CONFIRM is a convention in workflow.py that any
        # caller holding a transport can walk around - which is exactly what the
        # plumbing tests did before this existed.
        if method == "POST" and path == "/v5/order/create":
            from .capability import CapabilityError, consume
            try:
                consume(capability, params or {})
            except CapabilityError as exc:
                raise ValueError(f"order creation refused: {exc}") from None
        payload = params or {}; param_str = self.param_string(method, payload)
        if method=="POST" and path=="/v5/order/cancel":
            if set(payload)!={"category","symbol","orderLinkId"}:
                raise ValueError("cancel requires exactly category, symbol, and one orderLinkId")
            _validate_link_id(payload["orderLinkId"])
        for attempt in range(3):
            self._pace(method)
            headers = {"Content-Type":"application/json", "User-Agent":USER_AGENT}
            if private:
                timestamp = self._timestamp()
                signature, sign_type = self._sign(timestamp, param_str)
                headers.update({"X-BAPI-API-KEY":self.api_key,"X-BAPI-TIMESTAMP":timestamp,"X-BAPI-SIGN":signature,
                                "X-BAPI-RECV-WINDOW":str(self.recv_window),"X-BAPI-SIGN-TYPE":sign_type})
            url = self.base_url + path; data = None
            if method == "GET":
                if param_str: url += "?" + param_str
            else: data = json.dumps(payload,separators=(",",":"),ensure_ascii=False).encode()
            req = Request(url,data=data,headers=headers,method=method)
            try:
                with self.opener(req,timeout=timeout or self.timeout) as response: result=json.loads(response.read().decode("utf-8"))
            except HTTPError as exc:
                # A 5xx is transient and worth retrying; a 4xx is not.
                if exc.code >= 500 and attempt < 2:
                    self.sleep(self.random_uniform(.5,1.5)); continue
                raise TransportError(exc.code,"HTTP error") from None
            except (URLError,TimeoutError,OSError,json.JSONDecodeError) as exc:
                # A network failure is the most transient error there is, and
                # raising on the first one made every caller fail whenever the
                # link hiccuped. Retry before giving up.
                if attempt < 2:
                    self.sleep(self.random_uniform(.5,1.5)); continue
                raise TransportError("network",type(exc).__name__) from None
            code=result.get("retCode",-1)
            if code == 10006:
                self._rate_errors += 1
                if self._rate_errors >= 3:
                    self.sleep(10); self._rate_errors=0; self._last_call=self.clock()-.4
                elif attempt < 2: self.sleep(self.random_uniform(.5,1.5))
                if attempt < 2: continue
            else: self._rate_errors=0
            if code != 0: raise TransportError(code,str(result.get("retMsg","unknown error")))
            return result
        raise TransportError(10006,"rate limit retries exhausted")

    def check_clock(self, *, max_round_trip_ms=2000, attempts=3):
        """Measure the server offset, rejecting measurements that are too noisy.

        The offset is estimated as `server_time - midpoint(before, after)`. That
        estimate is only as good as the round-trip time: an 8-second request
        gives a midpoint with +/-4 seconds of uncertainty, which is why a slow
        link can report an 8-second offset on a machine whose clock is fine.

        The round trip is therefore measured and the sample is discarded when it
        is too slow to be informative. Retrying is the correct response to a
        noisy measurement; accepting it would apply a bogus correction.
        """
        best = None
        for _ in range(max(1, attempts)):
            before = int(self.clock() * 1000)
            result = self.call("GET", "/v5/market/time", private=False)
            after = int(self.clock() * 1000)
            round_trip = after - before
            data = result.get("result", {})
            server_ms = int(data.get("timeNano", int(data.get("timeSecond", 0)) * 1_000_000_000)) // 1_000_000
            if not server_ms:
                raise TransportError("clock", "market/time omitted server time")
            offset = server_ms - (before + after) // 2
            if best is None or round_trip < best[1]:
                best = (offset, round_trip, result)
            if round_trip <= max_round_trip_ms:
                break
        offset, round_trip, result = best
        self.last_clock_response = result
        self.last_round_trip_ms = round_trip
        if abs(offset) > 5000:
            raise TransportError(
                "clock",
                f"clock offset {offset}ms exceeds 5000ms "
                f"(round trip {round_trip}ms)")
        return offset

    def sync_clock(self):
        """Measure the server offset and apply it to every later timestamp.

        Measuring without applying is useless: the signature timestamp is built
        from the local clock, so a drifting machine fails every private call
        with retCode 10002 ("check your server timestamp or recv_window") even
        though `check_clock` reported a healthy offset. The offset is stored and
        added to the timestamp from then on.
        """
        self.clock_offset_ms = self.check_clock()
        return self.clock_offset_ms

    def _timestamp(self):
        """The signed timestamp, corrected for the measured server offset."""
        return str(int(self.clock() * 1000) + int(self.clock_offset_ms))

    def get_order_by_link_id(self, order_link_id, category="linear", symbol=None):
        _validate_link_id(order_link_id)
        if category not in {"linear","inverse","spot","option"}: raise ValueError("invalid category")
        params={"category":category,"orderLinkId":order_link_id}
        if symbol: params["symbol"]=symbol
        return self.call("GET", "/v5/order/realtime",params,private=True)

    def lookup_order_by_link_id(self,order_link_id,category="linear",symbol=None):
        return self.get_order_by_link_id(order_link_id,category,symbol)

    def cancel_order(self, order_link_id, category, symbol):
        _validate_link_id(order_link_id)
        if category not in {"linear","inverse","spot","option"} or not symbol: raise ValueError("valid category and symbol are required")
        return self.call("POST", "/v5/order/cancel",
                         {"category":category,"symbol":symbol,"orderLinkId":order_link_id},private=True)

    def close_position(self, symbol, side, qty, confirmation, category="linear", *,
                       journal=None, trade_id=None, journal_order_link_id=None,
                       reason="position closed", mistake_tag=""):
        if not isinstance(confirmation,str) or confirmation != "CONFIRM":
            raise ValueError('human confirmation must be exactly "CONFIRM"')
        if category not in {"linear","inverse"}: raise ValueError("reduceOnly close supports derivatives only")
        if side not in ("Buy","Sell"): raise ValueError("position side must be Buy or Sell")
        try:
            parsed=Decimal(str(qty))
            if not parsed.is_finite() or parsed <= 0: raise ValueError("qty must be positive and finite")
        except (InvalidOperation, TypeError, ValueError):
            raise ValueError("qty must be positive") from None
        trade=None
        if journal is not None:
            if (trade_id is None)==(journal_order_link_id is None):
                raise ValueError("provide exactly one of trade_id or journal_order_link_id with a journal")
            trade=journal.get_trade(trade_id) if trade_id is not None else journal.get_trade_by_order_link_id(journal_order_link_id)
            if trade is None or trade.get("closed_utc") is not None:
                raise ValueError("journal trade is missing or already closed")
            if trade["side"] != side:
                raise ValueError("position side does not match journal trade")
            if Decimal(str(trade["qty"])) != parsed:
                raise ValueError("close quantity must match the journal trade quantity")
        position_idx = self.detect_position_mode(category,symbol)
        order_side = "Sell" if side == "Buy" else "Buy"
        close_link=make_order_link_id(datetime.now(timezone.utc),
            {"symbol":symbol,"category":category,"position_side":side,"qty":str(qty),"operation":"close"})
        close_params={
            "category":category,"symbol":symbol,"side":order_side,"orderType":"Market","qty":str(qty),
            "reduceOnly":True,"positionIdx":1 if position_idx == 1 and side == "Buy" else
                          2 if position_idx == 1 and side == "Sell" else 0,"orderLinkId":close_link,
        }
        # A close is an order creation, so it needs the same capability. The
        # literal CONFIRM above is the human gate; the capability is what makes
        # the gate a barrier rather than a convention.
        from .capability import mint
        response=self.call("POST","/v5/order/create",close_params,private=True,
                           capability=mint(close_params))
        if trade is None: return response
        try:
            fill=self._confirmed_fill(response,close_link,parsed)
            if fill is None:
                looked_up=self.get_order_by_link_id(close_link,category,symbol)
                fill=self._confirmed_fill(looked_up,close_link,parsed)
            if fill is None:
                raise RuntimeError("full fill with average price is not yet confirmed")
            exit_price=fill
            direction=Decimal("1") if side=="Buy" else Decimal("-1")
            pnl=(exit_price-Decimal(str(trade["entry"])))*parsed*direction
            journal.close_trade(trade["id"],exit=str(exit_price),pnl_usd=pnl,
                                reason=reason,mistake_tag=mistake_tag)
        except Exception as exc:
            raise RuntimeError(f"close accepted; journal reconciliation required for orderLinkId {close_link}: {exc}") from None
        return response

    @staticmethod
    def _confirmed_fill(response,order_link_id,requested_qty):
        result=response.get("result",{}) if isinstance(response,dict) else {}
        candidates=result.get("list") if isinstance(result,dict) else None
        if isinstance(candidates,list):
            candidates=[row for row in candidates if row.get("orderLinkId")==order_link_id]
        else: candidates=[result] if isinstance(result,dict) else []
        for row in candidates:
            try:
                avg=Decimal(str(row.get("avgPrice","")))
                status=row.get("orderStatus")
                executed_text=row.get("cumExecQty")
                executed=Decimal(str(executed_text)) if executed_text not in (None,"") else None
                if avg<=0: continue
                if status and status!="Filled": continue
                if executed is not None and (not executed.is_finite() or executed<requested_qty): continue
                if status=="Filled" or executed is not None and executed>=requested_qty or not status and executed is None:
                    return avg
            except (InvalidOperation,TypeError,ValueError):
                continue
        return None

    def detect_position_mode(self, category, symbol):
        result=self.call("GET","/v5/position/list",{"category":category,"symbol":symbol},private=True)
        items=result.get("result",{}).get("list")
        if not isinstance(items,list) or not items: raise TransportError("position_mode","position mode data unavailable")
        try: indices={int(item["positionIdx"]) for item in items}
        except (KeyError,TypeError,ValueError): raise TransportError("position_mode","positionIdx missing or invalid") from None
        if indices.issubset({1,2}) and indices: return 1
        if indices == {0}: return 0
        raise TransportError("position_mode",f"ambiguous positionIdx values: {sorted(indices)}")

    def verify_margin_mode(self, symbol, category="linear"):
        result=self.call("GET","/v5/position/list",{"category":category,"symbol":symbol},private=True)
        items=result.get("result",{}).get("list")
        if not isinstance(items,list) or not items: raise TransportError("margin_mode","position data unavailable")
        modes=set()
        for item in items:
            if item.get("symbol") not in (None,"",symbol): continue
            if item.get("marginMode"): modes.add(str(item["marginMode"]).upper())
            elif str(item.get("tradeMode","")) == "1": modes.add("ISOLATED_MARGIN")
        # UTA2.0 deprecates tradeMode in position responses; account info is authoritative there.
        if not modes:
            account=self.call("GET","/v5/account/info",private=True).get("result",{})
            account_mode=str(account.get("marginMode","")).upper()
            if account_mode: modes.add(account_mode)
        if modes != {"ISOLATED_MARGIN"}:
            raise TransportError("margin_mode",f"{symbol} is not verifiably isolated (modes={sorted(modes)})")
        return True

    def set_isolated(self, symbol, leverage, category="linear",
                     max_leverage=None):
        from .sizing import assert_leverage
        assert_leverage(leverage, max_leverage)
        lev=str(leverage)
        account=self.call("GET","/v5/account/info",private=True).get("result",{})
        try: margin_status=int(account["unifiedMarginStatus"])
        except (KeyError,TypeError,ValueError): raise TransportError("account_mode","unifiedMarginStatus unavailable") from None
        switched=None
        if margin_status<5:
            switched=self.call("POST","/v5/position/switch-isolated",{
                "category":category,"symbol":symbol,"tradeMode":1,"buyLeverage":lev,"sellLeverage":lev},private=True)
        set_result=self.call("POST","/v5/position/set-leverage",{
            "category":category,"symbol":symbol,"buyLeverage":lev,"sellLeverage":lev},private=True)
        self.verify_margin_mode(symbol,category)
        return {"switch":switched,"leverage":set_result,"verified":True,"unifiedMarginStatus":margin_status}


def _validate_link_id(order_link_id):
    if not isinstance(order_link_id,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,36}",order_link_id):
        raise ValueError("orderLinkId must contain 1-36 letters, digits, dashes, or underscores")


def make_order_link_id(created_utc, fields):
    """Create a repeatable, Bybit-valid client ID for a frozen order plan."""
    dt=created_utc
    compact=dt.strftime("%Y%m%dT%H%M%S%f")[:18]+"Z"
    stable_fields={**fields,"created_utc":created_utc.isoformat(timespec="microseconds")}
    digest=hashlib.sha256(json.dumps(stable_fields,sort_keys=True,separators=(",",":")).encode()).hexdigest()[:8]
    value=f"aiexec-{compact}-{digest}"
    _validate_link_id(value)
    return value
