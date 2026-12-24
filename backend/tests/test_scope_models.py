import gzip
import hashlib
import json

import pytest

from app.agents.retrieval import digest
from app.agents.scope_model import MODEL_PATH, OTHER, load_scope, scope_rank
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS
from scripts.export_scope import compile_catalog

TRAIN = MODEL_PATH.parents[2] / "training"


def test_scope_matches_current_sql_and_training_metadata():
    catalog = json.loads((TRAIN / "scope-catalog.json").read_bytes())
    assert compile_catalog() == catalog
    packet = load_scope()
    meta = json.loads((TRAIN / "scope.stats.json").read_bytes())
    assert digest(catalog) == meta["schema_digest"] == packet["schema_digest"]
    assert packet["checksum"] == meta["checksum"]
    assert meta["coverage"] == {"objects": 24, "queries": 60, "reports": 46}
    assert meta["candidate_fits"] == 8 * meta["rounds"]
    for name, proof in zip(("report-phrases", "banking-v3"), meta["sources"], strict=True):
        content = gzip.decompress((TRAIN / (name + ".jsonl.gz")).read_bytes())
        assert hashlib.sha256(content).hexdigest() == proof["sha256"]
    for desk, ids in DASHBOARD_ALL_WIDGETS.items():
        assert set(packet["boards"][desk]["labels"]) == {OTHER, *ids}
        assert 1 <= meta["boards"][desk]["seed"] <= meta["rounds"]
        assert scope_rank(desk, "") == []
        assert scope_rank(desk, "unobservedtoken") == []
    assert scope_rank("ceo", "cost to income ratio")[0][0] == "ceo-cost-income"
    assert scope_rank("ceo", "customer account balances")[0][0] == OTHER
    assert scope_rank("arbitrary-board", "account balances") == []


def test_scope_rejects_corruption_and_out_of_catalog_labels(tmp_path):
    packet = json.loads(gzip.decompress(MODEL_PATH.read_bytes()))
    model = tmp_path / "invalid.gz"
    packet["boards"]["ceo"]["labels"][0] = "arbitrary-report"
    model.write_bytes(gzip.compress(json.dumps(packet).encode(), compresslevel=1))
    with pytest.raises(ValueError, match="checksum"):
        load_scope(model)
    del packet["checksum"]
    packet["checksum"] = digest(packet)
    model.write_bytes(gzip.compress(json.dumps(packet).encode(), compresslevel=1))
    with pytest.raises(ValueError, match="labels"):
        load_scope(model)
