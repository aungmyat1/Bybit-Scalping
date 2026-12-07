"""Bounded acquisition preflight: synthetic transports, external outputs only."""
import json
import sys
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import acquire_fd1b_history as acq  # noqa: E402
from bybit_ai_exec.dataset_identity import verify_identity  # noqa: E402

S = datetime(2021, 1, 1, tzinfo=timezone.utc)
NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)


def row(stamp):
    return [str(stamp), "100", "102", "99", "101", "1", "100"]


def payload(rows, **changes):
    result = dict(category="linear", symbol="BTCUSDT", list=rows)
    result.update(changes)
    return json.dumps(dict(retCode=0, result=result)).encode()


def scenario(tmp_path, n=3, *, mutate=None, **kwargs):
    start_ms = int(S.timestamp() * 1000)
    rows = [row(start_ms + i * acq.STEP_MS) for i in range(n)]
    requests = []
    sleeps = []

    def get(url):
        parsed = urlsplit(url)
        params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        assert parsed.scheme == "https" and parsed.netloc == "api.bybit.com"
        assert parsed.path == "/v5/market/kline"
        assert params["symbol"] == "BTCUSDT" and params["category"] == "linear"
        assert params["interval"] == "240" and params["limit"] == "1000"
        assert int(params["start"]) == start_ms
        assert int(params["end"]) < int(acq.END.timestamp() * 1000)
        requests.append(params)
        selected = [r for r in reversed(rows) if int(r[0]) <= int(params["end"])][:1000]
        return mutate(selected) if mutate else payload(selected)

    result = acq.acquire(tmp_path / "run", start=S, end=S + timedelta(hours=4*n),
                         now=NOW, get=get, sleep=sleeps.append, **kwargs)
    return result, requests, sleeps


def test_bounds_pagination_raw_retention_and_replay(tmp_path):
    result, calls, sleeps = scenario(tmp_path, 1004)
    assert len(calls) == 2 and sleeps == [1]
    assert int(calls[1]["end"]) < int(calls[0]["end"])
    out = tmp_path / "run"
    receipt = json.loads((out / "receipt.json").read_text())
    rows, raws = [], []
    for page in receipt["pages"]:
        raw = (out / page["raw"]).read_bytes()
        assert acq.sha(raw) == page["sha256"]
        rows.extend(acq.decode(raw, page["request"]["start"], page["request"]["end"]))
        raws.append(raw)
    rows.sort(key=lambda r: int(r[0]))
    replay = tmp_path / "replay.csv"
    acq.writer.write_csv(rows, replay, transform=acq.writer.DEFAULT_TRANSFORM)
    assert replay.read_bytes() == (out / "BTCUSDT_240m_bars.csv").read_bytes()
    manifest = json.loads((out / "BTCUSDT_240m_manifest.json").read_text())
    assert verify_identity(manifest) == result["dataset_identity"]
    assert manifest["raw_pages_sha256"] == acq.writer.raw_pages_sha256_of(raws)
    assert manifest["raw_sha256"] == acq.sha(b"".join(raws))
    assert result["status"] == "ACQUIRED_PENDING_CHECK" and result["rows"] == 1004


@pytest.mark.parametrize("kind", ["sealed", "gap", "duplicate", "order", "bad_price",
                                 "nonfinite", "wrong_symbol", "empty", "not_json"])
def test_invalid_responses_refuse_and_keep_raw_without_csv(tmp_path, kind):
    def mutate(rows):
        if kind == "sealed":
            rows[0] = [str(int(acq.END.timestamp()*1000)), "NOT_PARSED"] + ["x"]*5
        elif kind == "gap": rows.pop(1)
        elif kind == "duplicate": rows.append(rows[0])
        elif kind == "order": rows.reverse()
        elif kind == "bad_price": rows[0][1] = "-1"
        elif kind == "nonfinite": rows[0][1] = "NaN"
        elif kind == "wrong_symbol": return payload(rows, symbol="ETHUSDT")
        elif kind == "empty": rows = []
        elif kind == "not_json": return b"not json"
        return payload(rows)
    with pytest.raises(acq.AcquisitionRefusal): scenario(tmp_path, mutate=mutate)
    out = tmp_path / "run"
    assert (out / "raw/page-000.json").is_file()
    assert not (out / "BTCUSDT_240m_bars.csv").exists()
    assert json.loads((out / "receipt.json").read_text())["status"] == "REFUSED"
    if kind == "sealed":
        assert "OHLC not used" in (out / "receipt.json").read_text()


@pytest.mark.parametrize("option", ["future_end", "outside_start", "outside_end", "page_budget", "attempt_budget"])
def test_scope_refusal_before_network(tmp_path, option):
    kw = dict(start=acq.START, end=acq.END, now=NOW)
    if option == "future_end": kw["now"] = acq.END - timedelta(seconds=1)
    if option == "outside_start": kw["start"] = acq.START - timedelta(hours=4)
    if option == "outside_end": kw["end"] = acq.END + timedelta(hours=4)
    if option == "page_budget": kw["max_pages"] = 21
    if option == "attempt_budget": kw["max_attempts"] = 61
    def bomb(url): raise AssertionError("network reached")
    with pytest.raises(acq.AcquisitionRefusal):
        acq.acquire(tmp_path / "run", get=bomb, **kw)


def test_retry_and_attempt_caps(tmp_path):
    calls, sleeps = [], []
    def fail(url):
        calls.append(url)
        raise urllib.error.URLError("synthetic unavailable")
    with pytest.raises(acq.AcquisitionRefusal, match="retry budget"):
        acq.acquire(tmp_path / "run", start=S, end=S+timedelta(hours=4), now=NOW,
                    get=fail, sleep=sleeps.append)
    assert len(calls) == 3 and sleeps == [1, 1]
    rec = json.loads((tmp_path / "run/receipt.json").read_text())
    assert len(rec["requests"]) == 3 and all("error" in r for r in rec["requests"])
    calls.clear()
    with pytest.raises(acq.AcquisitionRefusal, match="attempt budget"):
        acq.acquire(tmp_path / "run2", start=S, end=S+timedelta(hours=4), now=NOW,
                    get=fail, sleep=lambda _: None, max_attempts=2)
    assert len(calls) == 2


def test_page_cap(tmp_path):
    with pytest.raises(acq.AcquisitionRefusal, match="page budget"):
        scenario(tmp_path, 1004, max_pages=1)


def test_http_rate_limit_stops_without_retry_and_retains_body(tmp_path):
    import io
    calls = []
    def fail(url):
        calls.append(url)
        raise urllib.error.HTTPError(url, 429, "limit", {}, io.BytesIO(b"limited"))
    with pytest.raises(acq.AcquisitionRefusal, match="HTTP 429"):
        acq.acquire(tmp_path / "run", now=NOW, get=fail)
    assert len(calls) == 1
    assert (tmp_path / "run/raw/http-error-001.bin").read_bytes() == b"limited"


@pytest.mark.parametrize("size", [0, acq.MAX_DATA_RESPONSE_BYTES,
                                  acq.MAX_DATA_RESPONSE_BYTES + 17])
def test_http_error_retains_and_hashes_complete_body(tmp_path, size):
    import io
    raw = b"x" * size
    calls = []
    def fail(url):
        calls.append(url)
        raise urllib.error.HTTPError(url, 429, "limit", {}, io.BytesIO(raw))
    with pytest.raises(acq.AcquisitionRefusal, match="HTTP 429"):
        acq.acquire(tmp_path / "run", now=NOW, get=fail)
    receipt = json.loads((tmp_path / "run/receipt.json").read_text())
    record = receipt["requests"][0]
    assert (tmp_path / "run" / record["raw"]).read_bytes() == raw
    assert record["sha256"] == acq.sha(raw)
    assert record["retained_bytes"] == size
    assert record["capture_complete"] is True
    assert record["hash_scope"] == "complete_body"
    assert receipt["status"] == "REFUSED" and len(calls) == 1
    assert not (tmp_path / "run/BTCUSDT_240m_bars.csv").exists()


def test_oversized_successful_transport_is_retained_before_refusal(tmp_path, monkeypatch):
    import io
    raw = b"z" * (acq.MAX_DATA_RESPONSE_BYTES + 17)
    class Opener:
        def open(self, request, timeout):
            assert request.get_method() == "GET" and timeout == 20
            return io.BytesIO(raw)
    monkeypatch.setattr(acq.urllib.request, "build_opener", lambda *a: Opener())
    with pytest.raises(acq.AcquisitionRefusal, match="size budget"):
        acq.acquire(tmp_path / "run", now=NOW, get=acq.http_get)
    receipt = json.loads((tmp_path / "run/receipt.json").read_text())
    record = receipt["requests"][0]
    assert (tmp_path / "run" / record["raw"]).read_bytes() == raw
    assert record["sha256"] == acq.sha(raw)
    assert record["retained_bytes"] == len(raw)
    assert record["capture_complete"] is True
    assert record["hash_scope"] == "complete_body"
    assert not (tmp_path / "run/BTCUSDT_240m_bars.csv").exists()


def test_output_refusals_do_not_write_repo_or_existing_directory(tmp_path):
    with pytest.raises(acq.AcquisitionRefusal, match="outside"):
        acq.acquire(ROOT / "data", now=NOW)
    (tmp_path / "keep").write_text("preserve")
    with pytest.raises(acq.AcquisitionRefusal, match="empty"):
        acq.acquire(tmp_path, now=NOW)
    assert (tmp_path / "keep").read_text() == "preserve"


def test_redirect_and_wrong_endpoint_refused():
    with pytest.raises(acq.AcquisitionRefusal, match="redirect"):
        acq.NoRedirect().redirect_request(None, None, 302, "", {}, "https://other")
    with pytest.raises(acq.AcquisitionRefusal, match="endpoint"):
        acq.http_get("https://example.com/v5/market/kline")
