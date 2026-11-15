"""推荐评测脚本:逐条调用 recommend(),输出每条查询的命中表与 hit@3 汇总。

用法(在 server/ 目录下):
    .venv/Scripts/python scripts/run_eval.py

MOCK 模式(MOCK_AI=true,默认)验证推荐管道的确定性,预期 hit@3 = 100%;
真实 LLM 模式(配置 .env 后设 MOCK_AI=false)用于度量推荐质量、迭代提示词。
"""

import asyncio
import json
import sys
from pathlib import Path

SERVER_DIR = Path(__file__).parents[1]
sys.path.insert(0, str(SERVER_DIR))

from app.data_store import load_library  # noqa: E402
from app.recommend import recommend  # noqa: E402

FIXTURE = SERVER_DIR / "tests" / "eval_queries.json"


def main() -> None:
    queries = json.loads(FIXTURE.read_text(encoding="utf-8"))
    lib = load_library()

    total_hits = 0
    total_expected = 0
    header = f"{'查询':<30} {'期望命中':<10} {'实际前3':<22} 结果"
    print(header)
    print("-" * len(header))

    for item in queries:
        result = asyncio.run(recommend(item["query"], lib))
        actual = [card["tech_id"] for card in result["cards"]][:3]
        expected = item["expected_tech_ids"]
        hits = [tech_id for tech_id in expected if tech_id in actual]
        total_hits += len(hits)
        total_expected += len(expected)
        mark = "✓ 全中" if len(hits) == len(expected) else "✗ 未全中"
        print(
            f"{item['query']:<30} {','.join(expected):<10} "
            f"{(','.join(actual) or '-'):<22} {mark}"
        )

    ratio = total_hits / total_expected if total_expected else 0.0
    print("-" * len(header))
    print(f"hit@3 = {total_hits}/{total_expected} = {ratio:.1%}")


if __name__ == "__main__":
    main()
