"""Read-only link to a local MetaTrader 5 terminal (VT Markets demo).

Attaches the official ``MetaTrader5`` Python package to one named terminal,
proves it is the right one, and exposes market and account reads only.

Fail-closed rules:

- The terminal is pinned by its **data folder** (the
  ``...\\MetaQuotes\\Terminal\\<hash>`` directory). The executable is resolved
  from that folder's ``origin.txt``, and after ``initialize`` the terminal's
  reported ``data_path`` must equal the pinned folder. Any other terminal is
  refused, even if it starts.
- The account must be a **demo** account (``trade_mode`` = demo) on the
  expected server. A real or contest account is refused.
- By default the terminal must already be running. ``initialize`` would
  otherwise start ``terminal64.exe``; that needs ``allow_launch=True``.
- No credentials are read or passed: the link uses the login already open in
  the terminal.
- The facade has no order, position-close or modify method. A test asserts this
  module never names an MT5 trading call.

MT5 data is a claim about the broker's contract, never about Bybit perpetuals.
"""
from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

DEFAULT_DATA_DIR = (
    r"C:\Users\aungp\AppData\Roaming\MetaQuotes\Terminal"
    r"\9BB124B7D418C7FB69DF2865535BA9BF"
)
DEFAULT_SERVER = "VTMarkets-Demo"
TERMINAL_EXE = "terminal64.exe"
ACCOUNT_TRADE_MODE_DEMO = 0  # MetaTrader5.ACCOUNT_TRADE_MODE_DEMO

ENV_DATA_DIR = "MT5_TERMINAL_DATA_DIR"
ENV_SERVER = "MT5_EXPECTED_SERVER"

TIMEFRAME_NAMES = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
TIMEFRAME_SECONDS = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800,
                     "H1": 3600, "H4": 14400, "D1": 86400}


class Mt5LinkError(RuntimeError):
    """Any refusal. The message names the reason."""


@dataclass(frozen=True)
class LinkConfig:
    data_dir: str = DEFAULT_DATA_DIR
    expected_server: str = DEFAULT_SERVER
    allow_launch: bool = False
    timeout_ms: int = 15000

    @classmethod
    def from_env(cls, *, data_dir=None, expected_server=None,
                 allow_launch=False, environ=None):
        env = os.environ if environ is None else environ
        return cls(
            data_dir=data_dir or env.get(ENV_DATA_DIR) or DEFAULT_DATA_DIR,
            expected_server=(expected_server or env.get(ENV_SERVER)
                             or DEFAULT_SERVER),
            allow_launch=allow_launch,
        )


def _norm(path) -> str:
    """Case- and separator-insensitive Windows path key."""
    return str(PureWindowsPath(str(path).strip().rstrip("\\/"))).casefold()


def read_origin(data_dir) -> str:
    """Install folder recorded by MT5 in ``<data_dir>/origin.txt``.

    MT5 writes it as UTF-16 with a BOM; tolerate UTF-8 as well.
    """
    path = Path(data_dir) / "origin.txt"
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise Mt5LinkError(f"cannot read {path}: {exc}") from exc
    for enc in ("utf-16", "utf-8-sig"):
        try:
            text = raw.decode(enc).strip().strip("\x00").strip()
        except UnicodeDecodeError:
            continue
        if text and ":" in text:
            return text
    raise Mt5LinkError(f"{path} does not name an install folder")


def resolve_terminal_exe(data_dir) -> str:
    install = read_origin(data_dir)
    return str(PureWindowsPath(install) / TERMINAL_EXE)


def running_terminal_paths(runner=subprocess.run) -> list[str] | None:
    """Executable paths of running terminal64.exe processes.

    Returns None when the process table cannot be read (non-Windows, or
    PowerShell unavailable); the caller treats that as "unknown".
    """
    if sys.platform != "win32" and runner is subprocess.run:
        return None
    cmd = [
        "powershell", "-NoProfile", "-NonInteractive", "-Command",
        "Get-CimInstance Win32_Process -Filter \"Name='terminal64.exe'\" "
        "| ForEach-Object { $_.ExecutablePath }",
    ]
    try:
        proc = runner(cmd, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]


def mask_login(value) -> str:
    s = str(value or "")
    return "*" * max(0, len(s) - 3) + s[-3:] if s else ""


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


@dataclass
class LinkReport:
    checks: list[Check] = field(default_factory=list)
    terminal: dict = field(default_factory=dict)
    account: dict = field(default_factory=dict)
    market: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return bool(self.checks) and all(c.ok for c in self.checks)

    def add(self, name, ok, detail=""):
        self.checks.append(Check(name, bool(ok), str(detail)))
        return ok


def _import_mt5():
    try:
        import MetaTrader5 as mt5  # noqa: N813
    except ImportError as exc:
        raise Mt5LinkError(
            "MetaTrader5 package is not installed in this environment. "
            "Install it with: python -m pip install -e .[mt5]"
        ) from exc
    return mt5


class Mt5Link:
    """Context manager: attach, verify, read, detach.

    ``with Mt5Link(cfg) as link: link.rates("BTCUSD", "H4", 50)``
    """

    def __init__(self, config: LinkConfig | None = None, *, mt5=None,
                 process_lister=running_terminal_paths):
        self.config = config or LinkConfig()
        self._mt5 = mt5
        self._process_lister = process_lister
        self._connected = False
        self.report = LinkReport()

    # -- lifecycle -------------------------------------------------------
    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def close(self):
        if self._connected and self._mt5 is not None:
            try:
                self._mt5.shutdown()
            finally:
                self._connected = False

    def connect(self) -> LinkReport:
        cfg, rep = self.config, self.report
        exe = resolve_terminal_exe(cfg.data_dir)
        rep.add("origin", True, exe)

        running = self._process_lister()
        if running is None:
            if not cfg.allow_launch:
                raise Mt5LinkError(
                    "cannot read the process table to confirm the terminal is "
                    "running; start it and retry, or pass --allow-launch")
            rep.add("terminal_running", True, "unknown (launch allowed)")
        else:
            is_up = any(_norm(p) == _norm(exe) for p in running)
            if not is_up and not cfg.allow_launch:
                raise Mt5LinkError(
                    f"terminal is not running: {exe}. Open it (logged in to "
                    f"{cfg.expected_server}) or pass --allow-launch")
            rep.add("terminal_running", True,
                    "running" if is_up else "not running, launch allowed")

        if self._mt5 is None:
            self._mt5 = _import_mt5()
        mt5 = self._mt5
        if not mt5.initialize(path=exe, timeout=cfg.timeout_ms):
            err = mt5.last_error()
            mt5.shutdown()
            raise Mt5LinkError(f"initialize failed for {exe}: {err}")
        self._connected = True
        try:
            self._verify()
        except Exception:
            self.close()
            raise
        return rep

    def _verify(self):
        cfg, rep, mt5 = self.config, self.report, self._mt5
        term = mt5.terminal_info()
        if term is None:
            raise Mt5LinkError(f"terminal_info unavailable: {mt5.last_error()}")
        data_path = getattr(term, "data_path", "")
        rep.terminal = {
            "name": getattr(term, "name", ""),
            "company": getattr(term, "company", ""),
            "build": getattr(term, "build", None),
            "path": getattr(term, "path", ""),
            "data_path": data_path,
            "connected": bool(getattr(term, "connected", False)),
            "trade_allowed": bool(getattr(term, "trade_allowed", False)),
        }
        if not rep.add("data_path", _norm(data_path) == _norm(cfg.data_dir),
                       data_path):
            raise Mt5LinkError(
                f"attached to the wrong terminal: data_path {data_path!r}, "
                f"expected {cfg.data_dir!r}")
        if not rep.add("broker_connected", rep.terminal["connected"],
                       "terminal connected to trade server"):
            raise Mt5LinkError("terminal is not connected to its trade server")

        acc = mt5.account_info()
        if acc is None:
            raise Mt5LinkError(
                f"no account logged in: {mt5.last_error()}")
        server = str(getattr(acc, "server", ""))
        mode = getattr(acc, "trade_mode", None)
        rep.account = {
            "login": mask_login(getattr(acc, "login", "")),
            "server": server,
            "company": getattr(acc, "company", ""),
            "currency": getattr(acc, "currency", ""),
            "leverage": getattr(acc, "leverage", None),
            "trade_mode": mode,
        }
        if not rep.add("demo_account", mode == ACCOUNT_TRADE_MODE_DEMO,
                       f"trade_mode={mode}"):
            raise Mt5LinkError(f"account is not demo (trade_mode={mode})")
        if not rep.add("server", server.casefold()
                       == cfg.expected_server.casefold(), server):
            raise Mt5LinkError(
                f"server {server!r} is not {cfg.expected_server!r}")

    # -- reads -----------------------------------------------------------
    def _need(self):
        if not self._connected:
            raise Mt5LinkError("not connected")
        return self._mt5

    def symbol(self, symbol) -> dict:
        mt5 = self._need()
        if not mt5.symbol_select(symbol, True):
            raise Mt5LinkError(f"symbol {symbol!r} not available")
        info = mt5.symbol_info(symbol)
        if info is None:
            raise Mt5LinkError(f"symbol {symbol!r} has no info")
        return {
            "symbol": symbol,
            "digits": int(info.digits),
            "point": float(info.point),
            "contract_size": float(info.trade_contract_size),
            "volume_min": float(info.volume_min),
            "volume_max": float(info.volume_max),
            "volume_step": float(info.volume_step),
            "stops_level_points": int(info.trade_stops_level),
        }

    def tick(self, symbol) -> dict:
        mt5 = self._need()
        t = mt5.symbol_info_tick(symbol)
        if t is None or float(t.bid) <= 0 or float(t.ask) <= 0:
            raise Mt5LinkError(f"no quote for {symbol!r}")
        return {"bid": float(t.bid), "ask": float(t.ask),
                "time_server": int(t.time)}

    def rates(self, symbol, timeframe="H4", count=100) -> list[dict]:
        """Closed bars only, oldest first. Times are broker server time."""
        mt5 = self._need()
        if timeframe not in TIMEFRAME_NAMES:
            raise Mt5LinkError(f"unknown timeframe {timeframe!r}")
        tf = getattr(mt5, f"TIMEFRAME_{timeframe}")
        # start_pos=1 skips the forming bar.
        rows = mt5.copy_rates_from_pos(symbol, tf, 1, int(count))
        if rows is None or len(rows) == 0:
            raise Mt5LinkError(
                f"no {timeframe} bars for {symbol!r}: {mt5.last_error()}")
        out = [{
            "time_server": int(r["time"]),
            "open": float(r["open"]), "high": float(r["high"]),
            "low": float(r["low"]), "close": float(r["close"]),
            "tick_volume": int(r["tick_volume"]),
            "spread": int(r["spread"]),
        } for r in rows]
        out.sort(key=lambda b: b["time_server"])
        return out


def check(config: LinkConfig, *, symbol="BTCUSD", timeframe="H4", bars=50,
          mt5=None, process_lister=running_terminal_paths) -> LinkReport:
    """Attach, verify, read one symbol, detach. Raises on refusal."""
    link = Mt5Link(config, mt5=mt5, process_lister=process_lister)
    with link:
        rep = link.report
        spec = link.symbol(symbol)
        q = link.tick(symbol)
        rows = link.rates(symbol, timeframe, bars)
        rep.add("symbol", True, symbol)
        rep.add("quote", q["ask"] >= q["bid"], f"bid={q['bid']} ask={q['ask']}")
        rep.add("bars", len(rows) >= min(bars, 1),
                f"{len(rows)} closed {timeframe} bars")
        rep.market = {"spec": spec, "quote": q, "bars": len(rows),
                      "last_bar_server": datetime.fromtimestamp(
                          rows[-1]["time_server"], timezone.utc)
                      .strftime("%Y-%m-%d %H:%M") + " (server time)"}
    return rep


def format_report(rep: LinkReport) -> str:
    lines = ["MT5 link (read-only, demo only)"]
    for c in rep.checks:
        lines.append(f"  {'PASS' if c.ok else 'FAIL':4}  {c.name:16} {c.detail}")
    if rep.terminal:
        t = rep.terminal
        lines.append(f"  terminal: {t['name']} build {t['build']} "
                     f"({t['company']})")
    if rep.account:
        a = rep.account
        lines.append(f"  account:  {a['login']} @ {a['server']} "
                     f"{a['currency']} 1:{a['leverage']}")
    if rep.market:
        m = rep.market
        lines.append(f"  market:   {m['spec']['symbol']} bid {m['quote']['bid']} "
                     f"ask {m['quote']['ask']}, {m['bars']} bars, last "
                     f"{m['last_bar_server']}")
    lines.append("RESULT: " + ("CONNECTED" if rep.ok else "FAILED"))
    return "\n".join(lines)


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(
        prog="mt5-link", description="Read-only MT5 terminal connection check")
    add_arguments(ap)
    return run(ap.parse_args(argv))


def add_arguments(ap):
    ap.add_argument("--data-dir", default=None,
                    help=f"terminal data folder (env {ENV_DATA_DIR})")
    ap.add_argument("--server", default=None,
                    help=f"expected demo server (env {ENV_SERVER})")
    ap.add_argument("--symbol", default="BTCUSD")
    ap.add_argument("--timeframe", default="H4", choices=TIMEFRAME_NAMES)
    ap.add_argument("--bars", type=int, default=50)
    ap.add_argument("--allow-launch", action="store_true",
                    help="let initialize() start terminal64.exe if not running")


def run(args) -> int:
    cfg = LinkConfig.from_env(data_dir=args.data_dir,
                              expected_server=args.server,
                              allow_launch=args.allow_launch)
    try:
        rep = check(cfg, symbol=args.symbol, timeframe=args.timeframe,
                    bars=args.bars)
    except Mt5LinkError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    print(format_report(rep))
    return 0 if rep.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
