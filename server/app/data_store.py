"""模拟成果库的数据访问层。

库文件位于仓库根 data/ 目录(techs/booths/experts/departments 四个 JSON)。
测试与导入流程可用环境变量 INNOVATION_DATA_DIR 指向隔离的数据目录。
"""

import json
import os
from collections import Counter
from pathlib import Path

_DEFAULT_DIR = Path(__file__).parents[2] / "data"

_LIB_FILES = ("techs", "booths", "experts", "departments")


def _data_dir() -> Path:
    override = os.environ.get("INNOVATION_DATA_DIR")
    return Path(override) if override else _DEFAULT_DIR


def load_library() -> dict:
    data_dir = _data_dir()
    lib = {}
    for name in _LIB_FILES:
        with open(data_dir / f"{name}.json", encoding="utf-8") as f:
            lib[name] = json.load(f)
    return lib


def save_library(lib: dict) -> None:
    data_dir = _data_dir()
    for name in _LIB_FILES:
        with open(data_dir / f"{name}.json", "w", encoding="utf-8") as f:
            json.dump(lib[name], f, ensure_ascii=False, indent=2)
            f.write("\n")


def get_tech(lib: dict, tech_id: str):
    for tech in lib["techs"]:
        if tech["id"] == tech_id:
            return tech
    return None


def get_booth(lib: dict, booth_id: str):
    for booth in lib["booths"]:
        if booth["id"] == booth_id:
            return booth
    return None


def experts_by_booth(lib: dict, booth_id: str) -> list:
    return [expert for expert in lib["experts"] if expert["booth_id"] == booth_id]


def hot_tags(lib: dict, limit: int = 8) -> list:
    counter = Counter()
    for tech in lib["techs"]:
        counter.update(tech.get("tags", []))
    return [{"tag": tag, "count": count} for tag, count in counter.most_common(limit)]
