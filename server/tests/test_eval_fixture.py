"""评测夹具的结构测试:数量、期望有效性、正负例约束、热门标签覆盖。"""

import json
from pathlib import Path

from app.data_store import load_library

FIXTURE = Path(__file__).parent / "eval_queries.json"
REQUIRED_TAGS = ["人工智能", "机器人", "新能源", "大数据", "智能制造", "数字化转型"]


def _queries():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_fixture_has_12_positive_queries_with_valid_expectations():
    queries = _queries()
    positives = [q for q in queries if not q.get("expect_empty")]
    assert len(positives) >= 12
    lib = load_library()
    valid_ids = {t["id"] for t in lib["techs"]}
    for item in positives:
        assert item["query"].strip(), item
        assert len(item["expected_tech_ids"]) >= 1, item
        assert set(item["expected_tech_ids"]) <= valid_ids, item


def test_fixture_negative_cases_well_formed():
    """负例必须显式 expect_empty,且不得同时携带期望命中(口径互斥)。"""
    queries = _queries()
    negatives = [q for q in queries if q.get("expect_empty")]
    assert len(negatives) >= 1, "评测集应包含负例(无匹配需求应拒答)"
    for item in negatives:
        assert not item.get("expected_tech_ids"), item


def test_fixture_covers_six_required_hot_tags():
    queries = _queries()
    lib = load_library()
    tech_by_id = {t["id"]: t for t in lib["techs"]}
    covered = set()
    for item in queries:
        for tech_id in item.get("expected_tech_ids", []):
            covered.update(tech_by_id[tech_id]["tags"])
    for tag in REQUIRED_TAGS:
        assert tag in covered, f"夹具未覆盖热门标签 {tag}"
