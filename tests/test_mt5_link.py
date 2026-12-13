"""Read-only MT5 link: terminal pinning, demo guard, no trading calls."""
import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from bybit_ai_exec import mt5_link as L

DATA = r"C:\Users\x\AppData\Roaming\MetaQuotes\Terminal\ABC123"
INSTALL = r"C:\Program Files\VT Markets (Pty) MT5 Terminal"
EXE = INSTALL + r"\terminal64.exe"


class FakeMt5:
    TIMEFRAME_H4 = 16388
    TIMEFRAME_M5 = 5

    def __init__(self, *, data_path=DATA, trade_mode=0,
                 server="VTMarkets-Demo", connected=True, init_ok=True):
        self.data_path, self.trade_mode = data_path, trade_mode
        self.server, self.connected, self.init_ok = server, connected, init_ok
        self.calls = []
        self.shut = 0

    def initialize(self, **kw):
        self.calls.append(("initialize", kw))
        return self.init_ok

    def shutdown(self):
        self.shut += 1

    def last_error(self):
        return (-1, "fake")

    def terminal_info(self):
        return SimpleNamespace(name="VT Markets MT5", company="VT Markets",
                               build=5000, path=INSTALL,
                               data_path=self.data_path,
                               connected=self.connected, trade_allowed=False)

    def account_info(self):
        return SimpleNamespace(login=12345678, server=self.server,
                               company="VT", currency="USD", leverage=500,
                               trade_mode=self.trade_mode)

    def symbol_select(self, s, on):
        return True

    def symbol_info(self, s):
        return SimpleNamespace(digits=2, point=0.01, trade_contract_size=1.0,
                               volume_min=0.01, volume_max=100.0,
                               volume_step=0.01, trade_stops_level=0)

    def symbol_info_tick(self, s):
        return SimpleNamespace(bid=90000.0, ask=90010.0, time=1_800_000_000)

    def copy_rates_from_pos(self, s, tf, start, n):
        self.calls.append(("rates", start, n))
        return [{"time": 1_800_000_000 - i * 14400, "open": 1.0, "high": 2.0,
                 "low": 0.5, "close": 1.5, "tick_volume": 10, "spread": 5}
                for i in range(n)]


@pytest.fixture
def data_dir(tmp_path):
    d = tmp_path / "ABC123"
    d.mkdir()
    (d / "origin.txt").write_bytes(INSTALL.encode("utf-16"))
    return d


def cfg(data_dir, **kw):
    # The fake terminal reports DATA; point the config at the real tmp folder
    # but compare against the fake's data_path.
    return L.LinkConfig(data_dir=str(data_dir), **kw)


def running(paths):
    return lambda: paths


def test_origin_utf16_resolves_exe(data_dir):
    assert L.resolve_terminal_exe(data_dir) == EXE


def test_connect_passes_pinned_exe_and_reads(data_dir):
    fake = FakeMt5(data_path=str(data_dir))
    rep = L.check(cfg(data_dir), mt5=fake, process_lister=running([EXE]))
    assert rep.ok
    assert fake.calls[0] == ("initialize", {"path": EXE, "timeout": 15000})
    assert ("rates", 1, 50) in fake.calls  # forming bar skipped
    assert rep.account["login"] == "*****678"
    assert fake.shut == 1


def test_not_running_refused_without_allow_launch(data_dir):
    fake = FakeMt5(data_path=str(data_dir))
    with pytest.raises(L.Mt5LinkError, match="not running"):
        L.check(cfg(data_dir), mt5=fake, process_lister=running([]))
    assert not fake.calls


def test_not_running_allowed_with_flag(data_dir):
    fake = FakeMt5(data_path=str(data_dir))
    rep = L.check(cfg(data_dir, allow_launch=True), mt5=fake,
                  process_lister=running([]))
    assert rep.ok


def test_unknown_process_table_refused(data_dir):
    with pytest.raises(L.Mt5LinkError, match="process table"):
        L.check(cfg(data_dir), mt5=FakeMt5(), process_lister=lambda: None)


def test_wrong_terminal_refused_and_detached(data_dir):
    fake = FakeMt5(data_path=r"C:\other\terminal")
    with pytest.raises(L.Mt5LinkError, match="wrong terminal"):
        L.check(cfg(data_dir), mt5=fake, process_lister=running([EXE]))
    assert fake.shut == 1


def test_real_account_refused(data_dir):
    fake = FakeMt5(data_path=str(data_dir), trade_mode=2)
    with pytest.raises(L.Mt5LinkError, match="not demo"):
        L.check(cfg(data_dir), mt5=fake, process_lister=running([EXE]))
    assert fake.shut == 1


def test_server_mismatch_refused(data_dir):
    fake = FakeMt5(data_path=str(data_dir), server="Other-Demo")
    with pytest.raises(L.Mt5LinkError, match="server"):
        L.check(cfg(data_dir), mt5=fake, process_lister=running([EXE]))


def test_disconnected_refused(data_dir):
    fake = FakeMt5(data_path=str(data_dir), connected=False)
    with pytest.raises(L.Mt5LinkError, match="not connected"):
        L.check(cfg(data_dir), mt5=fake, process_lister=running([EXE]))


def test_initialize_failure(data_dir):
    fake = FakeMt5(data_path=str(data_dir), init_ok=False)
    with pytest.raises(L.Mt5LinkError, match="initialize failed"):
        L.check(cfg(data_dir), mt5=fake, process_lister=running([EXE]))


def test_path_compare_ignores_case_and_trailing_sep():
    assert L._norm(DATA.lower() + "\\") == L._norm(DATA)


def test_env_overrides():
    c = L.LinkConfig.from_env(environ={L.ENV_DATA_DIR: "X", L.ENV_SERVER: "S"})
    assert (c.data_dir, c.expected_server, c.allow_launch) == ("X", "S", False)


def test_module_names_no_trading_call():
    src = Path(L.__file__).read_text(encoding="utf-8")
    tree = ast.parse(src)
    forbidden = {"order_send", "order_check", "positions_get", "orders_get",
                 "login"}
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    names |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not (names & forbidden), names & forbidden
