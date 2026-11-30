"""Read-only verification CLI."""
import json
import argparse
from .transport import BybitTransport
REDACTED_KEYS={"apikey","api_key","secret","signature","sign","rsapublickey","userid","uid","parentuid"}
def redact_for_report(obj):
    if isinstance(obj,dict):
        return {k:("[REDACTED]" if k.lower() in REDACTED_KEYS else redact_for_report(v)) for k,v in obj.items()}
    if isinstance(obj,list): return [redact_for_report(v) for v in obj]
    return obj
def main():
    parser=argparse.ArgumentParser(prog="bybit-ai-exec"); sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("clock"); sub.add_parser("verify"); args=parser.parse_args()
    client=BybitTransport()
    if args.command=="clock":
        offset=client.check_clock()
        print("market_time="+json.dumps(client.last_clock_response,separators=(",",":")))
        print(json.dumps({"offset_ms":offset})); return
    offset=client.check_clock()
    print("market_time="+json.dumps(client.last_clock_response,separators=(",",":")))
    print("clock_offset_ms="+str(offset))
    calls=[("api","/v5/user/query-api",{}),("wallet","/v5/account/wallet-balance",{"accountType":"UNIFIED"}),
           ("positions","/v5/position/list",{"category":"linear","settleCoin":"USDT"}),
           ("orders","/v5/order/realtime",{"category":"linear","settleCoin":"USDT"}),
           ("instrument","/v5/market/instruments-info",{"category":"linear","symbol":"BTCUSDT"}),
           ("spot_instrument","/v5/market/instruments-info",{"category":"spot","symbol":"BTCUSDT"})]
    for name,path,params in calls:
        try:
            public=path.startswith("/v5/market/")
            result=client.call("GET",path,params,private=not public)
            print(name+"="+json.dumps(redact_for_report(result),separators=(",",":")))
        except Exception as exc:
            print(name+"_ERROR="+str(exc))
if __name__=="__main__": main()
