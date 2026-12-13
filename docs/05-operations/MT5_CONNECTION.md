# MT5 connection (read-only, demo only)

Status: proposed

`src/bybit_ai_exec/mt5_link.py` attaches the official `MetaTrader5` Python
package to one local terminal and reads market data. It has no order, close or
modify method, and a test fails if the module ever names an MT5 trading call.
MT5 data describes the broker's contract (VT Markets), never Bybit perpetuals.

## Which terminal

| Setting | Default | Override |
|---|---|---|
| Terminal data folder | `C:\Users\aungp\AppData\Roaming\MetaQuotes\Terminal\9BB124B7D418C7FB69DF2865535BA9BF` | `--data-dir` or `MT5_TERMINAL_DATA_DIR` |
| Executable | read from that folder's `origin.txt` (`C:\Program Files\VT Markets (Pty) MT5 Terminal\terminal64.exe`) | none: always derived |
| Expected server | `VTMarkets-Demo` | `--server` or `MT5_EXPECTED_SERVER` |

## Refusals (all fail-closed)

1. `origin.txt` missing or unreadable.
2. The terminal is not running (unless `--allow-launch`). `initialize()` would
   otherwise start `terminal64.exe` on its own.
3. `initialize()` fails.
4. The attached terminal's `data_path` is not the pinned folder.
5. The terminal is not connected to its trade server.
6. No account is logged in, the account `trade_mode` is not demo, or the server
   is not the expected one.

No credentials are read or passed. The link uses the login already open in
the terminal. The account login is printed masked.

## Setup (once)

```powershell
cd "D:\Bybit Scalping"
.\.venv\Scripts\python.exe -m pip install -e ".[mt5]"
```

## Check

Open the VT Markets terminal, logged in to the demo account, then:

```powershell
.\.venv\Scripts\bybit-ai-exec.exe mt5-check --symbol BTCUSD --timeframe H4
```

Exit codes: `0` connected and all checks pass, `1` a check failed, `2` refused.

## Use from code

```python
from bybit_ai_exec.mt5_link import LinkConfig, Mt5Link

with Mt5Link(LinkConfig.from_env()) as link:
    bars = link.rates("BTCUSD", "H4", 200)  # closed bars, server time
```

Bar times are broker server time (VT: UTC+2, UTC+3 in US daylight time), not
UTC. Convert before comparing with Bybit bars.
