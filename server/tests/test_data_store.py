"""模拟成果库与数据访问层的契约测试。"""

import json
import os
import threading

import pytest

from app import data_store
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


# ---- save_library 原子写(P0-5) ----


def empty_lib():
    return {name: [] for name in data_store._LIB_FILES}


def test_save_serialization_failure_writes_nothing(tmp_path, monkeypatch):
    """任一表不可序列化时,必须在写盘前失败,四文件字节保持不变。"""
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(tmp_path))
    data_store.save_library(empty_lib())
    before = {p.name: p.read_bytes() for p in tmp_path.glob("*.json")}
    broken = empty_lib()
    broken["techs"] = [{"id": object()}]  # json.dumps 必然抛 TypeError
    with pytest.raises(TypeError):
        data_store.save_library(broken)
    after = {p.name: p.read_bytes() for p in tmp_path.glob("*.json")}
    assert before == after
    assert not list(tmp_path.glob("*.tmp"))


def test_save_concurrent_writes_leave_consistent_library(tmp_path, monkeypatch):
    """并发保存后,库内容必为某一版本的完整快照,且无临时文件残留。"""
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(tmp_path))
    data_store.save_library(empty_lib())

    def worker(count):
        local = empty_lib()
        local["techs"] = [{"id": f"T{i:03d}"} for i in range(1, count + 1)]
        data_store.save_library(local)

    threads = [threading.Thread(target=worker, args=(n,)) for n in (30, 60)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    loaded = load_library()
    assert len(loaded["techs"]) in (30, 60)
    assert not list(tmp_path.glob("*.tmp"))


# ---- 进程内 stat 快照缓存 ----


def _write_raw_lib(directory, lib):
    directory.mkdir(parents=True, exist_ok=True)
    for name in data_store._LIB_FILES:
        (directory / f"{name}.json").write_text(
            json.dumps(lib[name], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


def _spy_json_load(monkeypatch):
    calls = [0]
    real_json_load = data_store.json.load

    def counting_json_load(fp, *args, **kwargs):
        calls[0] += 1
        return real_json_load(fp, *args, **kwargs)

    monkeypatch.setattr(data_store.json, "load", counting_json_load)
    return calls


def test_load_library_hits_cache_without_rereading_disk(tmp_path, monkeypatch):
    """未改盘时重复调用 load_library 应命中缓存，跳过读盘与 JSON 解析。"""
    lib = empty_lib()
    lib["techs"] = [{"id": "T100", "name": "缓存测试技术", "tags": ["AI"]}]
    _write_raw_lib(tmp_path, lib)
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(tmp_path))

    read_calls = _spy_json_load(monkeypatch)

    first = load_library()
    assert read_calls[0] == 4
    assert first["techs"][0]["id"] == "T100"

    second = load_library()
    third = load_library()
    assert read_calls[0] == 4
    assert second == first
    assert third == first


def test_load_library_refreshes_on_external_modification(tmp_path, monkeypatch):
    """外部修改任一 JSON 文件后，下次 load_library 应立即失效并重载。"""
    lib = empty_lib()
    lib["techs"] = [{"id": "T100", "name": "初始版本"}]
    _write_raw_lib(tmp_path, lib)
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(tmp_path))

    assert load_library()["techs"][0]["name"] == "初始版本"

    updated_techs = [{"id": "T100", "name": "外部改写后的版本", "extra": True}]
    techs_path = tmp_path / "techs.json"
    techs_path.write_text(
        json.dumps(updated_techs, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    stat = techs_path.stat()
    os.utime(techs_path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))

    reloaded = load_library()
    assert reloaded["techs"][0]["name"] == "外部改写后的版本"


def test_save_library_refreshes_cache_and_isolates_caller_dict(tmp_path, monkeypatch):
    """save_library 应刷新对应目录缓存，后续 load 无需读盘且不受入参后续修改影响。"""
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(tmp_path))
    lib_v1 = empty_lib()
    lib_v1["techs"] = [{"id": "T001", "name": "V1"}]
    data_store.save_library(lib_v1)

    read_calls = _spy_json_load(monkeypatch)

    assert load_library()["techs"][0]["name"] == "V1"
    assert read_calls[0] == 0

    lib_v2 = empty_lib()
    lib_v2["techs"] = [{"id": "T001", "name": "V2"}]
    data_store.save_library(lib_v2)
    # 保存后再就地修改调用方传入的 dict，不应污染缓存
    lib_v2["techs"][0]["name"] = "MUTATED_AFTER_SAVE"

    loaded_v2 = load_library()
    assert loaded_v2["techs"][0]["name"] == "V2"
    assert read_calls[0] == 0


def test_load_library_returns_deep_copy_isolated_from_cache(tmp_path, monkeypatch):
    """就地修改 load_library 返回值不得污染后续调用的缓存快照。"""
    lib = empty_lib()
    lib["techs"] = [{"id": "T001", "name": "原始名称", "tags": ["视觉"]}]
    lib["departments"] = ["智能制造部"]
    _write_raw_lib(tmp_path, lib)
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(tmp_path))

    mutated = load_library()
    mutated["techs"][0]["name"] = "被篡改"
    mutated["techs"][0]["tags"].append("脏标签")
    mutated["departments"].append("伪造部门")

    clean = load_library()
    assert clean["techs"][0]["name"] == "原始名称"
    assert clean["techs"][0]["tags"] == ["视觉"]
    assert clean["departments"] == ["智能制造部"]


def test_load_library_respects_innovation_data_dir_switching(tmp_path, monkeypatch):
    """切换 INNOVATION_DATA_DIR（含相对路径与恢复默认目录）缓存按解析路径隔离。"""
    dir_a = tmp_path / "dir_a"
    dir_b = tmp_path / "dir_b"
    lib_a = empty_lib()
    lib_a["techs"] = [{"id": "TA", "name": "目录A技术"}]
    lib_b = empty_lib()
    lib_b["techs"] = [{"id": "TB", "name": "目录B技术"}]
    _write_raw_lib(dir_a, lib_a)
    _write_raw_lib(dir_b, lib_b)

    read_calls = _spy_json_load(monkeypatch)

    monkeypatch.setenv("INNOVATION_DATA_DIR", str(dir_a))
    assert load_library()["techs"][0]["id"] == "TA"
    assert read_calls[0] == 4

    monkeypatch.setenv("INNOVATION_DATA_DIR", str(dir_b))
    assert load_library()["techs"][0]["id"] == "TB"
    assert read_calls[0] == 8

    # 相对路径指向同一解析目录，应命中 dir_a 缓存且不触发读盘
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("INNOVATION_DATA_DIR", "dir_a")
    assert load_library()["techs"][0]["id"] == "TA"
    assert read_calls[0] == 8

    # 清除环境变量应回落到默认 data/ 目录，不与 dir_a/dir_b 串库
    monkeypatch.delenv("INNOVATION_DATA_DIR", raising=False)
    default_techs = json.loads(
        (data_store._DEFAULT_DIR / "techs.json").read_text(encoding="utf-8")
    )
    assert load_library()["techs"] == default_techs

