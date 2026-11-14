"""模拟成果库与数据访问层的契约测试。"""

from app.data_store import get_tech, hot_tags, load_library

REQUIRED_HOT_TAGS = ["人工智能", "机器人", "新能源", "大数据", "智能制造", "数字化转型"]


def test_library_loads_with_20_techs():
    lib = load_library()
    assert set(lib.keys()) == {"techs", "booths", "experts", "departments"}
    assert len(lib["techs"]) == 20


def test_tech_referential_integrity():
    lib = load_library()
    booth_ids = {b["id"] for b in lib["booths"]}
    dept_names = set(lib["departments"])
    for t in lib["techs"]:
        assert t["booth_id"] in booth_ids, t["id"]
        assert t["department"] in dept_names, t["id"]


def test_booth_data_integrity():
    lib = load_library()
    assert len(lib["booths"]) == 10
    dept_names = set(lib["departments"])
    locations = [b["location"] for b in lib["booths"]]
    assert len(locations) == len(set(locations)), "展台位置必须唯一"
    for b in lib["booths"]:
        assert b["department"] in dept_names, b["id"]
        assert 0 <= b["x"] and 0 <= b["y"] and b["w"] > 0 and b["h"] > 0
        assert b["x"] + b["w"] <= 100 and b["y"] + b["h"] <= 60


def test_first_three_techs_match_spec_verbatim():
    lib = load_library()
    t1, t2, t3 = lib["techs"][0], lib["techs"][1], lib["techs"][2]
    assert (t1["id"], t1["name"], t1["department"], t1["booth_id"]) == (
        "T001", "自适应协作机器人系统", "智能制造部", "A12",
    )
    assert t1["tags"] == ["机器人", "人工智能", "自动化"]
    assert (t2["id"], t2["name"], t2["department"], t2["booth_id"]) == (
        "T002", "AI视觉质检解决方案", "质量控制部", "B03",
    )
    assert t2["tags"] == ["人工智能", "机器视觉", "质量检测"]
    assert (t3["id"], t3["name"], t3["department"], t3["booth_id"]) == (
        "T003", "高效储能技术", "能源技术部", "C07",
    )
    assert t3["tags"] == ["新能源", "储能", "清洁能源"]


def test_required_hot_tags_each_cover_two_techs():
    lib = load_library()
    counter = {}
    for t in lib["techs"]:
        for tag in t["tags"]:
            counter[tag] = counter.get(tag, 0) + 1
    for tag in REQUIRED_HOT_TAGS:
        assert counter.get(tag, 0) >= 2, f"热门标签 {tag} 覆盖不足 2 条技术"


def test_hot_tags_sorted_desc():
    lib = load_library()
    tags = hot_tags(lib)
    counts = [item["count"] for item in tags]
    assert counts == sorted(counts, reverse=True)
    assert len(counts) >= 2 and counts[0] >= counts[1]


def test_get_tech_missing_returns_none():
    lib = load_library()
    assert get_tech(lib, "T999") is None
    assert get_tech(lib, "T001")["name"] == "自适应协作机器人系统"
