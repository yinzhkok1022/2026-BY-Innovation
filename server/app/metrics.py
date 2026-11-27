"""进程内存搜索量计数(原型阶段用)。"""

_count = 0


def bump_search() -> None:
    global _count
    _count += 1


def search_count() -> int:
    return _count


def reset_search() -> None:
    global _count
    _count = 0
