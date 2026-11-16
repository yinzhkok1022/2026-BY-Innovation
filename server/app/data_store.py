"""模拟成果库的数据访问层。

库文件位于仓库根 data/ 目录(techs/booths/experts/departments 四个 JSON)。
测试与导入流程可用环境变量 INNOVATION_DATA_DIR 指向隔离的数据目录。
"""

import json
import os
import threading
import uuid
from collections import Counter
from pathlib import Path

_DEFAULT_DIR = Path(__file__).parents[2] / "data"

_LIB_FILES = ("techs", "booths", "experts", "departments")

# load/save 共用一把进程内锁:并发导入不再交错写,Windows 下 os.replace
# 期间也不会读到半新半旧的文件组合
_IO_LOCK = threading.RLock()


def _data_dir() -> Path:
    override = os.environ.get("INNOVATION_DATA_DIR")
    return Path(override) if override else _DEFAULT_DIR


def load_library() -> dict:
    data_dir = _data_dir()
    lib = {}
    with _IO_LOCK:
        for name in _LIB_FILES:
            with open(data_dir / f"{name}.json", encoding="utf-8") as f:
                lib[name] = json.load(f)
    return lib


def save_library(lib: dict) -> None:
    """原子写:先全部序列化(失败则零写入),再临时文件 + os.replace 逐个替换。

    单文件替换是原子的,任一环节失败都不会留下被截断的半截 JSON;
    临时文件名带调用方标识(进程+线程):并发保存互不干扰,finally 清理
    也不会误删其他调用在途的临时文件(锁外清理曾是并发 500 根因)。
    """
    data_dir = _data_dir()
    payloads = {
        name: json.dumps(lib[name], ensure_ascii=False, indent=2) + "\n"
        for name in _LIB_FILES
    }
    call_id = f"{os.getpid()}.{uuid.uuid4().hex[:8]}"
    tmp_files: dict[str, Path] = {}
    try:
        with _IO_LOCK:
            for name, text in payloads.items():
                tmp = data_dir / f"{name}.json.{call_id}.tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(text)
                    f.flush()
                    os.fsync(f.fileno())
                tmp_files[name] = tmp
            for name, tmp in tmp_files.items():
                os.replace(tmp, data_dir / f"{name}.json")
    finally:
        for tmp in tmp_files.values():
            tmp.unlink(missing_ok=True)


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
