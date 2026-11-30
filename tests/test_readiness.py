import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from readiness import _fresh_db  # noqa: E402


def test_readiness_refuses_to_delete_an_existing_database(tmp_path):
    path = tmp_path / "existing.db"
    path.write_bytes(b"preserve me")
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        _fresh_db(path)
    assert path.read_bytes() == b"preserve me"


def test_readiness_accepts_a_new_database_path(tmp_path):
    path = tmp_path / "new.db"
    assert _fresh_db(path) == path
    assert not path.exists()
