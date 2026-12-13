import copy
import json

from bybit_ai_exec import mt5_strategies as ms


def _db():
    return ms.load()


def test_repo_database_validates():
    errors, _ = ms.validate(_db())
    assert errors == []


def test_no_candidate_is_ready_and_ids_unique():
    db = _db()
    ids = [c["id"] for c in db["candidates"]]
    assert len(ids) == len(set(ids))
    for c in db["candidates"]:
        if c["readiness"] == ms.READY:
            assert all(r["state"] == "HAVE" for r in c["requirements"])


def test_b1_blocked_and_linked_to_registry():
    b1 = next(c for c in _db()["candidates"] if c["id"] == "B1-BTC-H4")
    assert b1["readiness"] == ms.BLOCKED
    assert b1["registry_unit"] == "B1"
    assert b1["mt5_ea"] is None
    assert b1["data_admission"]["verdict"] == "REJECT"


def test_ready_with_missing_item_is_refused():
    db = _db()
    c = next(c for c in db["candidates"] if c["id"] == "ASW5R-V120-EURUSD-M15")
    c["readiness"] = ms.READY
    c["blockers"] = []
    errors, _ = ms.validate(db)
    assert any("ASW5R-V120-EURUSD-M15" in e and "READY" in e for e in errors)


def test_all_have_computes_ready():
    c = {"closed": False, "blockers": [],
         "requirements": [{"item": i, "state": "HAVE"} for i in ms.REQUIRED_ITEMS]}
    assert ms.compute_readiness(c) == ms.READY
    c["requirements"][0]["state"] = "OWNER"
    assert ms.compute_readiness(c) == ms.BLOCKED


def test_duplicate_id_and_hash_mismatch(tmp_path):
    db = _db()
    db["candidates"].append(copy.deepcopy(db["candidates"][0]))
    errors, _ = ms.validate(db)
    assert any("duplicate" in e for e in errors)

    db = _db()
    c = next(c for c in db["candidates"] if c["id"] == "B1-BTC-H4")
    c["source_contract"]["sha256"] = "0" * 64
    errors, _ = ms.validate(db)
    assert any("sha256 mismatch" in e for e in errors)


def test_external_clone_missing_file_is_error(tmp_path):
    db = _db()
    errors, _ = ms.validate(db, {"mt5-1144985": str(tmp_path)})
    assert any("source missing" in e for e in errors)


def test_stale_requirements_doc_detected():
    db = _db()
    c = next(c for c in db["candidates"] if c["id"] == "B1-BTC-H4")
    c["requirements"][0]["source"] = "changed"
    errors, _ = ms.validate(db)
    assert any("out of date" in e for e in errors)


def test_null_status_needs_reason():
    db = _db()
    c = next(c for c in db["candidates"] if c["id"] == "B1-BTC-H4")
    c["status"]["edgelab_verdict"] = {"value": None}
    errors, _ = ms.validate(db)
    assert any("null without a reason" in e for e in errors)


def test_database_is_json_with_schema():
    raw = json.loads(ms.DB_PATH.read_text(encoding="utf-8"))
    assert raw["schema"] == ms.SCHEMA
