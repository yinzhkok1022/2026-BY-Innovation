# AGENTS.md

2026 跨部门创新技术展 · AI 智能导航平台(高保真原型)。参观者自然语言提问 → 后端粗排 + LLM(可 MOCK)精选 → 返回技术卡片/展台/专家。开发环境为 Windows。

## 目录

- `web/` — Vue 3 + Vite + Element Plus + Pinia 前端(参观端 + `/admin` 管理后台)
- `server/` — FastAPI 后端(Layer: `routers/` 路由 → `recommend.py`/`chat.py`/`importer.py` 业务 → `data_store.py` 数据访问 → `data/` JSON;`llm.py` 是唯一 LLM 触点)
- `data/` — 唯一持久层,四个 JSON:techs / booths / experts / departments;后端启动加载、导入合并后写回
- `docs/` — 设计方案与实施计划(见下"必读文档")

## 命令

```bash
# 后端(server/ 下,venv 已建好)
.venv/Scripts/uvicorn app.main:app --port 8000     # Linux/macOS 用 .venv/bin/
.venv/Scripts/python -m pytest tests/ -v           # 105 项测试,pytest-asyncio auto 模式
.venv/Scripts/python scripts/run_eval.py           # 推荐评测,MOCK 模式预期 hit@3=100%
.venv/Scripts/python scripts/hash_password.py      # 生成 ADMIN_PASSWORD_HASH(管理口令哈希)

# 前端(web/ 下)
npm run dev        # 5173,/api 已代理到 8000
npm test           # vitest run(收藏 store / 鉴权 store / 配色工具)
npm run build      # 产物 web/dist/,后端检测到即自动托管(SPA 回退)
npm run e2e        # Playwright(36 项;专用隔离后端,勿在 8000 被开发后端占用时跑)
```

无 lint/typecheck 配置(Ruff/ESLint 均未接入);改动正确性靠 pytest + vitest 验证。

## 架构红线(必须遵守)

1. **防幻觉**:LLM 输出只贡献"选哪些技术 + 推荐理由文案";展台编号、部门、专家等结构化事实一律读自 `data/` JSON。LLM 返回的候选集之外 `tech_id` 一律丢弃(`recommend.py` 已实现,勿绕过)。
2. **MOCK 开关**:`MOCK_AI=true`(默认)全离线可演示;`MOCK_AI=false` 但无 `LLM_API_KEY` 时启动直接报错,不静默降级。配置在 `server/.env`(已 gitignore,勿提交),从 `.env.example` 复制。
3. **写回统一走 `data_store.save_library()`**;导入的新部门自动收录进 departments。测试需要隔离数据目录时设 `INNOVATION_DATA_DIR` 环境变量(见 `data_store.py`)。
4. **Excel 导入**模板/校验/合并逻辑都在 `importer.py`(中文表头 → 字段映射 `FIELD_MAP`);新导入的展台无坐标,占位放到示意图底部一行。改校验规则要同步 `tests/test_importer.py`。

## 前后端约定

- 前端 fetch 全部走相对路径 `/api/...`(`web/src/api/`),开发期靠 vite proxy 到 8000,不要写绝对 localhost URL。
- 后端路由前缀统一 `/api`;响应字段名与 `data/` JSON 字段保持一致(importer `FIELD_MAP` 是字段权威来源)。
- 首页视觉按 `docs/AI技术展用户端界面示意图.png` 还原;`techs.json` T001–T003 的名称/标签/展台号/部门与示意图一致(简介文案以 `data/techs.json` 为准),不要改动其文案。

## 必读文档

改推荐/AI 链路前先读 `docs/2026跨部门创新技术展_AI智能技术导航平台方案.md`(第 7 节即上面的红线)与 `docs/superpowers/specs/2026-11-14-ai-expo-prototype-design.md`。

## 提交规范

`feat:` / `fix:` / `test:` 前缀 + 中文描述(与现有 git 历史一致)。
