"""推荐评测脚本:查询级 hit@3 / MRR@3 / 负例拒答率,支持阈值与退出码。

用法(在 server/ 目录下):
    .venv/Scripts/python scripts/run_eval.py                        # 默认阈值 100%
    .venv/Scripts/python scripts/run_eval.py --threshold 0.9        # 自定义阈值
    .venv/Scripts/python scripts/run_eval.py --data-dir <dir>       # 隔离数据目录

指标口径:
- hit@3      查询级:该查询的前 3 结果命中任一期望 id 即记 1(负例条目拒答正确记 1);
- MRR@3      仅正例条目参与:期望 id 首次出现的倒数排名均值;
- 拒答率     仅负例(expect_empty)条目参与:返回空结果的比例。
MOCK 模式(MOCK_AI=true,默认)验证推荐管道的确定性,预期三项均为 100%;
真实 LLM 模式(配置 .env 后设 MOCK_AI=false)用于度量推荐质量、迭代提示词。
低于阈值时退出码为 1,可直接接入 CI 门禁。
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

SERVER_DIR = Path(__file__).parents[1]
sys.path.insert(0, str(SERVER_DIR))

from app.data_store import load_library  # noqa: E402
from app.recommend import recommend  # noqa: E402

FIXTURE = SERVER_DIR / "tests" / "eval_queries.json"


async def evaluate(queries: list[dict], lib: dict) -> list[dict]:
    """逐条评测,返回 {query, expected, actual, expect_empty, hit, rr, note}。"""
    rows = []
    for item in queries:
        result = await recommend(item["query"], lib)
        actual = [card["tech_id"] for card in result["cards"]][:3]
        expected = item.get("expected_tech_ids") or []
        expect_empty = bool(item.get("expect_empty"))

        if expect_empty:
            correct = len(actual) == 0
            rows.append({
                "query": item["query"], "expected": "∅", "actual": actual,
                "expect_empty": True, "hit": int(correct),
                "rr": 0.0, "note": "拒答正确" if correct else "应拒答却出结果",
            })
            continue

        hit = int(any(tech_id in actual for tech_id in expected))
        rr = 0.0
        for rank, tech_id in enumerate(actual, start=1):
            if tech_id in expected:
                rr = 1.0 / rank
                break
        rows.append({
            "query": item["query"], "expected": expected, "actual": actual,
            "expect_empty": False, "hit": hit,
            "rr": rr, "note": "✓ 全中" if hit and rr == 1.0 else ("✗ 未中" if not hit else "命中非首位"),
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="推荐链路评测(hit@3 / MRR@3 / 负例拒答)")
    parser.add_argument("--threshold", type=float, default=1.0,
                        help="hit@3 最低阈值(0-1),低于则退出码 1,默认 1.0")
    parser.add_argument("--data-dir", default=None,
                        help="覆盖数据目录(等价 INNOVATION_DATA_DIR)")
    args = parser.parse_args()

    if args.data_dir:
        os.environ["INNOVATION_DATA_DIR"] = args.data_dir

    queries = json.loads(FIXTURE.read_text(encoding="utf-8"))
    lib = load_library()
    rows = asyncio.run(evaluate(queries, lib))

    header = f"{'查询':<26} {'期望':<10} {'实际前3':<22} 结果"
    print(header)
    print("-" * len(header))
    for row in rows:
        print(
            f"{row['query']:<26} "
            f"{(','.join(row['expected']) if isinstance(row['expected'], list) else row['expected']):<10} "
            f"{(','.join(row['actual']) or '-'):<22} {row['note']}"
        )

    positives = [row for row in rows if not row["expect_empty"]]
    negatives = [row for row in rows if row["expect_empty"]]
    hit_rate = sum(row["hit"] for row in rows) / len(rows) if rows else 0.0
    mrr = sum(row["rr"] for row in positives) / len(positives) if positives else 0.0
    refusal = sum(row["hit"] for row in negatives) / len(negatives) if negatives else 1.0

    print("-" * len(header))
    print(f"hit@3 = {hit_rate:.1%}(查询级,{len(rows)} 条)")
    print(f"MRR@3 = {mrr:.3f}(正例 {len(positives)} 条)")
    if negatives:
        print(f"拒答率 = {refusal:.1%}(负例 {len(negatives)} 条)")

    if hit_rate < args.threshold:
        print(f"未达阈值 {args.threshold:.0%},评测失败", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
