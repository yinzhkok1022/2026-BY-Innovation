"""模拟成果库的数据访问层。

库文件位于仓库根 data/ 目录(techs/booths/experts/departments 四个 JSON)。
测试与导入流程可用环境变量 INNOVATION_DATA_DIR 指向隔离的数据目录。
"""

import copy
import json
import os
import re
import threading
import uuid
from collections import Counter
from pathlib import Path

_DEFAULT_DIR = Path(__file__).parents[2] / "data"

_LIB_FILES = ("techs", "booths", "experts", "departments")

# load/save 共用一把进程内锁:并发导入不再交错写,Windows 下 os.replace
# 期间也不会读到半新半旧的文件组合
_IO_LOCK = threading.RLock()

# 进程内库快照缓存:以解析后的目录路径为键,记录 (4 文件 stat 签名, 库字典快照)
_LIB_CACHE: dict[Path, tuple[tuple[tuple[int, int], ...], dict]] = {}


def _data_dir() -> Path:
    override = os.environ.get("INNOVATION_DATA_DIR")
    return Path(override) if override else _DEFAULT_DIR


def _stat_signature(data_dir: Path) -> tuple[tuple[int, int], ...]:
    return tuple(
        (st.st_mtime_ns, st.st_size)
        for st in ((data_dir / f"{name}.json").stat() for name in _LIB_FILES)
    )


def load_library() -> dict:
    data_dir = _data_dir()
    cache_key = data_dir.resolve()
    with _IO_LOCK:
        try:
            sig = _stat_signature(data_dir)
        except OSError:
            _LIB_CACHE.pop(cache_key, None)
            raise
        cached = _LIB_CACHE.get(cache_key)
        if cached is not None and cached[0] == sig:
            return copy.deepcopy(cached[1])

        _LIB_CACHE.pop(cache_key, None)
        lib = {}
        for name in _LIB_FILES:
            with open(data_dir / f"{name}.json", encoding="utf-8") as f:
                lib[name] = json.load(f)
        _LIB_CACHE[cache_key] = (sig, lib)
        return copy.deepcopy(lib)


def save_library(lib: dict) -> None:
    """原子写:先全部序列化(失败则零写入),再临时文件 + os.replace 逐个替换。

    单文件替换是原子的,任一环节失败都不会留下被截断的半截 JSON;
    临时文件名带调用方标识(进程+线程):并发保存互不干扰,finally 清理
    也不会误删其他调用在途的临时文件(锁外清理曾是并发 500 根因)。
    """
    data_dir = _data_dir()
    cache_key = data_dir.resolve()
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
            _LIB_CACHE.pop(cache_key, None)
            for name, tmp in tmp_files.items():
                os.replace(tmp, data_dir / f"{name}.json")
            _LIB_CACHE[cache_key] = (
                _stat_signature(data_dir),
                {name: json.loads(text) for name, text in payloads.items()},
            )
    finally:
        for tmp in tmp_files.values():
            tmp.unlink(missing_ok=True)
    try:
        from app.recommend import clear_recommend_cache
        clear_recommend_cache()
    except Exception:  # noqa: BLE001
        pass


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


_GENERIC_SUFFIX_RE = re.compile(r"(解决方案|演示系统|系统|平台|工具)$")
_ICON_RULES = (
    (re.compile(r"视觉|质检|质量|安全|防护|巡检"), "shield"),
    (re.compile(r"客服|数字员工|对话"), "chat"),
    (re.compile(r"会议|纪要|报表|办公|流程|RPA", re.IGNORECASE), "file"),
    (re.compile(r"数据|治理|分析|画像|大屏"), "layers"),
    (re.compile(r"机器人|叉车|协作|自动化"), "bot"),
    (re.compile(r"能源|储能|光伏|电池|节能"), "bolt"),
    (re.compile(r"大模型|问答|知识|智能|人工智能|数字化"), "cloud"),
)


def _prompt_icon(tech: dict) -> str:
    text = " ".join(
        str(part)
        for part in (
            tech.get("name", ""),
            tech.get("field", ""),
            " ".join(tech.get("tags") or []),
            tech.get("department", ""),
        )
        if part
    )
    for pattern, icon in _ICON_RULES:
        if pattern.search(text):
            return icon
    return "bulb"


def _compact_label(name: str, max_len: int = 9) -> str:
    text = (name or "").strip()
    if len(text) > max_len:
        shortened = _GENERIC_SUFFIX_RE.sub("", text).strip()
        if shortened:
            text = shortened
    if len(text) > max_len:
        return text[: max_len - 1] + "…"
    return text


def _first_clause(text: str, max_len: int = 44) -> str:
    raw = (text or "").strip()
    if not raw:
        return ""
    head = re.split(r"[。；;\n]", raw, maxsplit=1)[0].strip(" ,，、:：")
    if len(head) > max_len:
        return head[:max_len]
    return head


def _build_quick_prompt(tech: dict) -> dict:
    name = str(tech.get("name") or "").strip()
    clause = (
        _first_clause(tech.get("scenarios", ""))
        or _first_clause(tech.get("problems", ""))
        or _first_clause(tech.get("summary", ""))
    )
    if clause and clause != name:
        query = f"寻找{name}相关方案，关注{clause}"
    else:
        query = f"了解{name}相关技术方案与合作支持"
    return {
        "id": f"auto-{str(tech.get('id', '')).lower()}",
        "tech_id": tech.get("id", ""),
        "field": tech.get("field", ""),
        "icon": _prompt_icon(tech),
        "label": _compact_label(name),
        "query": query[:180],
    }


def quick_prompts(lib: dict, limit: int = 4) -> list[dict]:
    """基于当前成果库自动提炼代表性快捷提问词(跨领域去重,导入新数据自动刷新)。"""
    techs = [t for t in lib.get("techs", []) if t.get("name")]
    if not techs or limit <= 0:
        return []

    field_counts = Counter(t.get("field") or "" for t in techs)
    first_seen: dict[str, int] = {}
    for idx, tech in enumerate(techs):
        first_seen.setdefault(tech.get("field") or "", idx)

    ordered_fields = sorted(
        field_counts.keys(),
        key=lambda f: (-field_counts[f], first_seen[f]),
    )

    chosen: list[dict] = []
    chosen_ids: set[str] = set()

    # 第一轮:高频领域优先,每个领域取最具代表性(有场景/问题字段优先)的 1 项成果
    for field in ordered_fields:
        if len(chosen) >= limit:
            break
        bucket = [t for t in techs if (t.get("field") or "") == field]
        bucket.sort(
            key=lambda t: (
                0 if (t.get("scenarios") or t.get("problems")) else 1,
                0 if t.get("tags") else 1,
            )
        )
        pick = bucket[0]
        chosen.append(pick)
        chosen_ids.add(pick.get("id", ""))

    # 第二轮:若领域种类少于 limit,跨部门补齐剩余名额
    if len(chosen) < limit:
        seen_depts = {t.get("department", "") for t in chosen}
        remaining = [t for t in techs if t.get("id", "") not in chosen_ids]
        remaining.sort(key=lambda t: 0 if t.get("department", "") not in seen_depts else 1)
        for tech in remaining:
            if len(chosen) >= limit:
                break
            chosen.append(tech)
            chosen_ids.add(tech.get("id", ""))
            seen_depts.add(tech.get("department", ""))

    return [_build_quick_prompt(t) for t in chosen]
