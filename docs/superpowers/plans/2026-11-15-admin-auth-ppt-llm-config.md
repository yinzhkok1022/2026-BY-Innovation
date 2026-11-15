# 管理员门禁 + PPT 导入 + 大模型配置 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 管理后台加单账号登录门禁；新增 PPT(每文件一项技术)导入与大模型配置(可编辑热生效)两个管理界面。

**Architecture:** 后端新增 `auth.py`(token 内存集 + FastAPI 依赖)与 `runtime_config.py`(gitignored JSON 覆盖 env 单例,热生效)；`ppt_importer.py` 规则抽取 + MOCK 时跳过 LLM、真模型时 `complete_json` 归纳,校验/提交复用既有 `validate_rows`/`commit_rows`。前端 Pinia auth store + 路由守卫,新增登录页、PPT 导入页、LLM 配置页。

**Tech Stack:** FastAPI/pydantic-settings/python-pptx(openpyxl 已有)；Vue 3 + Element Plus + Pinia + vue-router；pytest(asyncio auto, httpx ASGITransport) + vitest + Playwright。

**Spec:** `docs/superpowers/specs/2026-11-15-admin-auth-ppt-llm-config.md`(本计划 + 用户四项决策:混合 PPT 解析/单账号/配置热生效持久化/不留 PPT 原文件)。

## Global Constraints

- 红线1: LLM 输出仅作表单预填值,入库前管理员人工确认;展台编号永不自动生成;`llm.py` 仍是唯一 LLM 触点。
- 红线2: `MOCK_AI=true` 全离线可演示;生效配置 mock_ai=false 且无 key 时启动直接报错(`RuntimeError("LLM_API_KEY 未配置")`)。
- 红线3: 写回统一走 `data_store.save_library()`(经 `commit_rows`)。
- 前端 fetch 全部相对路径 `/api/...`;路由前缀 `/api`;`techs.json` T001–T003 文案不动。
- 测试隔离: 数据目录 `INNOVATION_DATA_DIR`;LLM 配置文件 `INNOVATION_LLM_CONFIG_FILE`(同模式,指向不存在文件=纯 env)。
- 提交规范 `feat:`/`fix:`/`test:` + 中文描述;Windows 下后端命令用 `.venv/Scripts/`。
- localStorage 键名: `innovation-admin-token`;默认账号 admin/admin123。

## Review Focus

1. `Authorization` 头缺失/非 Bearer/坏 token → 401 而非 500(test_auth.py::test_admin_stats_requires_token)。
2. llm-config 保存时 api_key 留空 → 保留旧值,不覆盖为空(test_llm_config.py::test_save_empty_key_keeps_existing)。
3. PPT 无标题页/空页/全空文本 → 不崩溃,返回空字段可编辑卡片(test_ppt_importer.py::test_extract_slides_handles_blank)。
4. 测试/E2E 误写真实 `server/.llm-config.json` → `INNOVATION_LLM_CONFIG_FILE` 隔离(test_llm_config + playwright webServer env)。
5. 未登录直调 `/api/admin/import/commit` → 401(test_auth.py::test_commit_requires_token)。

---

### Task 1: 后端认证(登录/登出/me/依赖 + 既有接口挂鉴权)

**Files:**
- Create: `server/app/auth.py`
- Modify: `server/app/config.py`(加 `admin_username: str = "admin"`、`admin_password: str = "admin123"`)
- Modify: `server/app/routers/admin.py`(`APIRouter(dependencies=[Depends(require_admin)])`)
- Modify: `server/app/main.py`(include auth.router)
- Modify: `server/.env.example`(+ADMIN_USERNAME/ADMIN_PASSWORD 两行)
- Test: `server/tests/test_auth.py`;Modify `server/tests/conftest.py`(fixture `admin_headers`);Modify `server/tests/test_importer.py`、`server/tests/test_admin_stats.py`(所有 admin 请求带 `admin_headers`)

**Interfaces:**
- Produces: `auth.require_admin`(FastAPI 依赖,读 `Authorization: Bearer <token>`,无效 401 detail="未登录或登录已过期");`auth.router`(POST `/api/admin/login` body `{username,password}` → `{token}` / 401 detail="用户名或密码错误";POST `/api/admin/logout`;GET `/api/admin/me` → `{username}`)。token = `secrets.token_hex(32)`,存模块级 `set`。conftest fixture `admin_headers -> dict`(走真实 login)。

- [ ] Step 1: 写 `test_auth.py` 六个用例: `test_login_ok_returns_token`、`test_login_wrong_password_401`、`test_admin_stats_requires_token`(401)、`test_me_returns_username`、`test_logout_invalidates_token`(logout 后 me 401)、`test_commit_requires_token`(未登录 POST `/api/admin/import/commit` → 401)
- [ ] Step 2: `pytest tests/test_auth.py -v` 期望 FAIL(404/导入错误)
- [ ] Step 3: 实现 auth.py + config 字段 + admin.py 挂依赖 + main.py include;conftest 加 `admin_headers`
- [ ] Step 4: `pytest tests/test_auth.py tests/test_importer.py tests/test_admin_stats.py -v` 全 PASS
- [ ] Step 5: `git commit -m "feat: 管理后台单账号登录门禁(Bearer token + 接口鉴权)"`

### Task 2: 运行时 LLM 配置(热生效 + 持久化)

**Files:**
- Create: `server/app/runtime_config.py`
- Modify: `server/app/config.py`(+`model_config = SettingsConfigDict(env_file=".env", extra="ignore")`,修复 .env 不加载)
- Modify: `server/app/main.py`(lifespan 改调 `runtime_config.validate_effective_llm()`)
- Modify: `server/app/routers/admin.py`(GET/POST `/api/admin/llm-config`)
- Modify: `.gitignore`(+`server/.llm-config.json`)
- Test: `server/tests/test_llm_config.py`

**Interfaces:**
- Produces: `runtime_config.config_path() -> Path`(`INNOVATION_LLM_CONFIG_FILE` 环境变量优先,默认 `server/.llm-config.json`,**每次调用时读 env**);`effective_settings() -> dict`(键 mock_ai/llm_base_url/llm_api_key/llm_model,env 单例为底、runtime JSON 覆盖);`save_runtime(cfg: dict) -> None`(mock_ai=false 时 base_url/api_key/model 任一为空抛 `ValueError("...未配置")`;写文件 + 应用到 settings 单例);`validate_effective_llm() -> None`(生效配置违反红线2 抛 RuntimeError);`masked_key(key) -> str`(空→`""`,非空→`"••••"+key[-4:]`)。路由 GET 返回 `{mock_ai, llm_base_url, llm_api_key: masked, llm_api_key_set, llm_model}`;POST body `{mock_ai, llm_base_url, llm_api_key?, llm_model}`(api_key 空串=保留旧值),ValueError→400,成功返回同 GET 形状。
- Consumes: `auth.require_admin`(Task 1)、`app.config.settings`。

- [ ] Step 1: 写 `test_llm_config.py`(fixture: `monkeypatch.setenv("INNOVATION_LLM_CONFIG_FILE", tmp_path/"llm.json")`): `test_get_masks_key`、`test_save_updates_settings_and_persists`(断言 `settings.mock_ai` 翻转 + 文件落盘)、`test_save_invalid_rejected_400`、`test_save_empty_key_keeps_existing`、`test_validate_effective_llm`(先 RuntimeError,写 runtime 文件带 key 后通过)
- [ ] Step 2: `pytest tests/test_llm_config.py -v` 期望 FAIL
- [ ] Step 3: 实现 runtime_config.py + 路由 + config/main 修改 + .gitignore
- [ ] Step 4: `pytest tests/test_llm_config.py tests/test_health.py -v` PASS
- [ ] Step 5: `git commit -m "feat: 大模型配置在线编辑与热生效(运行时配置文件持久化)"`

### Task 3: PPT 导入后端(解析 + 校验接口)

**Files:**
- Modify: `server/requirements.txt`(+`python-pptx`;venv 执行 `.venv/Scripts/pip install python-pptx`)
- Create: `server/app/ppt_importer.py`
- Modify: `server/app/routers/admin.py`(POST `/api/admin/import/ppt/validate`,单文件 multipart,解析异常→400 "PPT 解析失败,请上传 .pptx 文件")
- Test: `server/tests/test_ppt_importer.py`

**Interfaces:**
- Produces: `ppt_importer.extract_slides(content: bytes) -> list[dict]`(每页 `{no:int, title:str, texts:list[str]}`,title 取 `slide.shapes.title`,texts 取其余 shape 的 `text_frame` 非空段);`rule_extract(slides) -> dict`(slide1 标题→name;封面含"部门/单位"行→department;关键词桶→字段: 简介/概述/背景→summary、核心技术/关键技术/技术原理→core_tech、问题/痛点/挑战→problems、应用场景/场景/应用→scenarios、优势/亮点/价值→advantages、案例/成效/效果/落地→cases;title 或正文首段命中即整页归桶,未命中兜底进 summary;`field`/`booth_id` 置空);`llm_extract(slides) -> dict|None`(`settings.mock_ai` 为真→None;否则 `await llm.complete_json(_SYSTEM_PROMPT, _user_prompt, {})`,异常→None,提示词要求仅输出 FIELD_MAP["tech"] 字段 JSON);`parse_ppt(content) -> dict`(先规则,再合并 LLM 非空字段,补齐 11 个 tech 字段默认空值)。路由返回 `{"fields": <tech dict>, "row": <validate_rows 单行>}`。
- Consumes: `importer.validate_rows`、`importer.FIELD_MAP`、`llm.complete_json`、`data_store.load_library`、`auth.require_admin`。

- [ ] Step 1: 写 `test_ppt_importer.py`: helper `build_pptx(pages: list[dict]) -> bytes`(python-pptx 内存构造);用例 `test_extract_slides_reads_titles_and_bodies`、`test_extract_slides_handles_blank`(无标题页/空页不崩)、`test_rule_extract_maps_buckets`、`test_validate_ppt_endpoint`(isolated_lib + admin_headers,封面标题出现在 fields.name,row.status 为 error 因 booth_id 缺失)、`test_ppt_commit_flow`(validate → 手工补 booth_id=A12 → POST 既有 `/api/admin/import/commit` → `load_library()` techs 含新卡)
- [ ] Step 2: `pytest tests/test_ppt_importer.py -v` 期望 FAIL
- [ ] Step 3: pip 安装 + 实现 ppt_importer.py + 路由
- [ ] Step 4: `pytest tests/test_ppt_importer.py tests/test_importer.py -v` PASS
- [ ] Step 5: `git commit -m "feat: PPT 技术导入(MOCK 规则抽取 + 真模型 LLM 归纳,复用导入校验)"`

### Task 4: 前端登录门禁

**Files:**
- Create: `web/src/stores/auth.js`、`web/src/api/auth.js`、`web/src/views/admin/LoginView.vue`
- Modify: `web/src/router/index.js`(+`/login` 路由、`beforeEach` 守卫:`to.path.startsWith('/admin')` 且未登录 → `/login?redirect=to.fullPath`)
- Modify: `web/src/App.vue`(独立布局条件扩为 `/admin*` 或 `/login`)
- Modify: `web/src/api/admin.js`(request 助手: 附 `Authorization` 头(读 localStorage token);401 → 清 token 跳 `/login`)
- Test: `web/src/stores/auth.test.js`(模式照既有 store 测试)

**Interfaces:**
- Produces: store `useAuth`(`token` ref、`isAuthenticated` computed、`login(username,password)`、`logout()`;localStorage 键 `innovation-admin-token`);api `adminLogin({username,password})`、`adminLogout()`(POST `/api/admin/login|logout`,401 抛 detail)。
- Consumes: Task 1 后端接口。

- [ ] Step 1: 写 `web/src/stores/auth.test.js`: `test_login_saves_token`、`test_logout_clears_token`(fetch mock)
- [ ] Step 2: `npm test -- auth` 期望 FAIL
- [ ] Step 3: 实现 store/api/LoginView/守卫/App.vue/admin.js 鉴权头
- [ ] Step 4: `npm test` PASS
- [ ] Step 5: `git commit -m "feat: 管理后台登录页与前端路由守卫"`

### Task 5: 前端三个管理界面

**Files:**
- Create: `web/src/views/admin/PPTImportView.vue`、`web/src/views/admin/LlmConfigView.vue`
- Modify: `web/src/router/index.js`(+`/admin/import/ppt`、`/admin/llm`)
- Modify: `web/src/views/admin/AdminHomeView.vue`(头部导航链接: 成果导入/PPT 导入/大模型配置 + 退出登录按钮)
- Modify: `web/src/views/admin/ImportView.vue`(标题改"Excel 全表导入")
- Modify: `web/src/api/admin.js`(+`validatePpt(file)`、`fetchLlmConfig()`、`saveLlmConfig(payload)`)

**Interfaces:**
- Consumes: `validatePpt` → `{"fields","row"}`(Task 3);`commitImport(rows)`(既有,rows 形如 `{row_id, sheet:"tech", status:"ok", errors:[], data}`);`fetchBooths()`(既有 api/index.js);`fetchLlmConfig/saveLlmConfig`(Task 2 形状);`useAuth.logout()`。
- Produces: 页面 `/admin/import/ppt`(多文件 .pptx 上传→逐文件卡片,可编辑 9 个字段 + booth_id 下拉,缺 booth_id/错误行禁用确认)、`/admin/llm`(表单 + 当前生效状态标签,保存成功提示)。

- [ ] Step 1: 实现两个页面 + 路由 + api 扩展 + AdminHome 导航(PPT 页 UI 模式照 ImportView: el-card 分步、el-table/el-form、commit 结果提示)
- [ ] Step 2: `npm run build` 通过;`npm run dev` 手工冒烟(见 Task 7)
- [ ] Step 3: `git commit -m "feat: PPT 导入与大模型配置管理界面"`

### Task 6: E2E 看护更新

**Files:**
- Modify: `web/e2e/helpers.ts`(+`adminLogin(page)`、导出默认账号常量)
- Modify: `web/e2e/admin-import.spec.ts`(beforeEach 登录)
- Create: `web/e2e/admin-llm.spec.ts`(打开 /admin/llm → 保存 mock 配置 → 提示成功;断言 localStorage 有 token 的守卫跳转: 未登录访问 /admin → /login)
- Modify: `web/playwright.config.ts`(webServer env 加 `INNOVATION_LLM_CONFIG_FILE=server/.e2e-llm-config.json`,并预置该文件为空/删除残留)

- [ ] Step 1: helpers 加 adminLogin;admin-import.spec.ts 各 describe 的 beforeEach 先登录
- [ ] Step 2: 新增 admin-llm.spec.ts(守卫跳转 + 配置保存往返)
- [ ] Step 3: `npm run e2e` 全绿
- [ ] Step 4: `git commit -m "test: E2E 看护补登录门禁与大模型配置页"`

### Task 7: 全量验证

- [ ] Step 1: `server/.venv/Scripts/python -m pytest tests/ -v` 全绿(31 项存量 + 新增)
- [ ] Step 2: `web/` 下 `npm test`、`npm run build`、`npm run e2e` 全绿
- [ ] Step 3: 手工冒烟(双服务起跑): 未登录访问 /admin 跳登录 → 登录 → Excel 模板下载+导入 → PPT 上传抽取/补展台编号/导入 → 前台 `/all` 可见 → /admin/llm 改配置保存 → `GET /api/admin/stats` 带 token 正常、重启后配置仍在
- [ ] Step 4: 修复发现的问题后复跑对应验证
