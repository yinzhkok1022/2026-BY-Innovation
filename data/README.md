# data/ — 模拟成果库(唯一持久层)

四个 JSON 文件由后端启动时加载,管理后台 Excel/PPT 导入合并后经 `data_store.save_library()` 写回。

## 文件与字段

| 文件 | 记录 | 必填字段 |
| --- | --- | --- |
| `techs.json` | 技术成果(`T\d{3}`) | id / name / department / field / summary / booth_id / tags |
| `booths.json` | 展台(`[A-Z]\d{2}`,含地图坐标 x/y/w/h) | id / name / department / location |
| `experts.json` | 驻场专家(`E\d{3}`) | id / name / department / booth_id |
| `departments.json` | 部门字典(字符串数组,导入新部门自动收录) | — |

## 引用方向(重要约定)

**单向引用 + 运行时派生**,这是 `docs/superpowers/plans/2026-11-14-ai-expo-prototype.md` 明确的设计取舍:

- `techs.booth_id → booths.id`、`experts.booth_id → booths.id` 是仅有的两条外键;
- `techs` **没有** `expert_ids` 字段,`booths` **没有** `tech_ids` 字段——
  展台关联的技术/专家由 API 层(`library.py`)按 `booth_id` 反向派生,专家与技术的关联经 `department + booth_id` 间接推断;
- 请勿手工给 JSON 加反向数组:两处维护同一关系必然漂移,派生逻辑已有测试看护(`tests/test_data_store.py` 的引用完整性契约)。

## 坐标与占位

- 展台坐标为示意图 100×60 坐标系下的 SVG 矩形(x/y/w/h),种子展台位于 y ≤ 46 区域;
- 导入模板不含坐标列,新展台由 `importer._placeholder_rect()` 自动放入底部占位区(y ≥ 50),
  以库内已占格数为基数递增——分多批导入占位不重叠;
- 前端渲染前会以 `Number.isFinite` 过滤坐标不完整的记录,但请保持数据源完整。

## 隔离与校验

- 测试/E2E 通过环境变量 `INNOVATION_DATA_DIR` 指向副本目录,仓库种子不被写动;
- 引用完整性(悬空 booth_id、重复 ID、越界部门、ID 格式)由 `tests/test_data_store.py` 看护,改数据结构请同步测试。
