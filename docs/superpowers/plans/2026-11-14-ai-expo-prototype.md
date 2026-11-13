# AI 技术展高保真原型 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 按 [设计文档](../specs/2026-11-14-ai-expo-prototype-design.md) 交付 PC 优先的高保真原型:Vue 3 前端还原示意图首页、FastAPI 小服务把用户需求 + 模拟成果库交给 LLM(OpenAI 兼容,MOCK 可切)做真实推荐,含详情/地图/收藏/对话与 Excel 导入闭环。

**Architecture:** 前后端分离两个本地服务,前端 `/api` 代理到后端。模拟库为仓库根 `data/` 下 4 个 JSON 文件,后端启动加载、导入合并后写回。LLM 只负责"选哪些技术 + 推荐理由文案",展台/部门/专家等结构化事实一律从 JSON 库读取。`MOCK_AI=true`(默认)时完全离线可演示。

**Tech Stack:** Vue 3(`<script setup>`, JS)+ Vite ^5 + Vue Router 4 + Pinia;Element Plus 仅管理后台。Python ≥3.10 + FastAPI + httpx + openpyxl + pydantic-settings;测试 pytest + pytest-asyncio(asyncio_mode=auto),前端收藏 store 用 vitest。

**Spec:** `docs/superpowers/specs/2026-11-14-ai-expo-prototype-design.md`(实现者需同时阅读本计划与该设计文档)

## Global Constraints

- API JSON 字段统一 **snake_case**(如 `tech_id`、`booth_name`)。
- 结构化事实(展台编号、展台名、部门、专家姓名)**一律读自 `data/` JSON**;LLM 输出只允许贡献"选哪些技术"与"推荐理由文案",字段校验不过即丢弃。
- `MOCK_AI` 默认 `true`;真实调用参数 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` 全部走 `server/.env`(提交 `.env.example`,`.env` 不入库)。
- 前端**不显示匹配百分比**,推荐卡片以排序序号(1/2/3)表达匹配度;UI 文案全部中文。
- 热门标签固定覆盖:人工智能、机器人、新能源、大数据、智能制造、数字化转型(每个 ≥2 条技术)。
- 原型无登录/权限;收藏存 localStorage;一项技术仅关联一个展台。
- 模拟库前 3 条技术**逐字使用**(与示意图一致,评测与 mock 依赖):T001 自适应协作机器人系统(A12/智能制造部,标签 机器人/人工智能/自动化)、T002 AI视觉质检解决方案(B03/质量控制部,标签 人工智能/机器视觉/质量检测)、T003 高效储能技术(C07/能源技术部,标签 新能源/储能/清洁能源)。
- 展台地图 SVG `viewBox="0 0 100 60"`,booth 含 `x,y,w,h`(0–100 / 0–60)。

## Review Focus

1. **LLM 幻觉编号/字段** → LLM 返回的 `tech_id` 不在候选集内必须被丢弃,卡片字段重建自库。测试:Task 4(monkeypatch 返回含未知 id)。
2. **异常用户输入**(空串、200 字超长、纯符号)→ 返回空结果或 422,不得 500。测试:Task 4。
3. **Excel 表头错位/必填缺失/展台号不存在** → 返回行级错误报告,不得 crash、不得静默跳过。测试:Task 11。
4. **`MOCK_AI=false` 但 key 未配置** → 启动时明确报错,不得静默走 mock 或空白。测试:Task 3。
5. **收藏刷新后丢失** → localStorage 持久化,刷新仍在。测试:Task 7(vitest)。
6. **`.env` 意外入库** → `git check-ignore` 必须命中。验证:Task 1。

---

### Task 1: 项目骨架(前后端可跑、全部路由占位)

**Files:**
- Create: `.gitignore`、`web/`(Vite 脚手架)、`web/vite.config.js`、`web/src/router/index.js`、`web/src/views/{HomeView,TechDetailView,BoothMapView,AllTechView,FavoritesView,AboutView,admin/AdminHomeView,admin/ImportView}.vue`(占位)、`web/src/assets/styles/main.css`
- Create: `server/requirements.txt`、`server/pytest.ini`、`server/.env.example`、`server/app/main.py`、`server/app/config.py`、`server/tests/test_health.py`

**Interfaces:**
- Produces: FastAPI app(`server/app/main.py`),`GET /api/health → {"status":"ok"}`;前端路由路径:`/`(首页)、`/tech/:id`、`/map`、`/all`、`/favorites`、`/about`、`/admin`、`/admin/import`。config.py 提供 `settings` 单例(本任务先只含 `MOCK_AI: bool = True`)。

- [ ] **Step 1: 脚手架与依赖**

```bash
npm create vite@latest web -- --template vue
cd web && npm i vue-router@4 pinia
cd .. && mkdir -p server/app server/tests
python -m venv server/.venv
server/.venv/Scripts/pip install fastapi "uvicorn[standard]" httpx openpyxl python-multipart pydantic-settings pytest pytest-asyncio
```

`server/requirements.txt` 固定以上 pip 包名;`server/pytest.ini` 内容 `[pytest]\nasyncio_mode = auto`。

- [ ] **Step 2: 写失败测试** `server/tests/test_health.py`

```python
from fastapi.testclient import TestClient
from app.main import app

def test_health():
    resp = TestClient(app).get("/api/health")
    assert resp.status_code == 200 and resp.json() == {"status": "ok"}
```

- [ ] **Step 3: 实现 main.py / config.py**

`main.py`:创建 FastAPI,挂 `CORSMiddleware`(allow_origins=["*"]),注册 `/api/health`,后续任务在此追加 router。`config.py`:pydantic-settings `Settings`,本任务仅 `mock_ai: bool = True`,`settings = Settings()`。

- [ ] **Step 4: 跑通测试与两个 dev server**

Run: `cd server && .venv/Scripts/python -m pytest tests/test_health.py -v` → PASS;
`server/.venv/Scripts/uvicorn app.main:app --port 8000` 与 `cd web && npm run dev` 同开,浏览器打开 `http://localhost:5173` → 占位首页可见,`http://localhost:8000/api/health` 返回 ok。

- [ ] **Step 5: 路由占位 + 布局壳 + .gitignore + 代理**

`router/index.js` 注册全部 8 条路径,每个 View 先渲染一行标题文字(关于我们 `AboutView.vue` 直接写死静态内容:活动介绍三段 + 版权行)。`App.vue` 含左侧导航(智能推荐/展台地图/全部技术/我的收藏/关于我们,底部"探索创新 连接未来"),`/admin*` 两条路由用无侧栏的简单布局。`main.css` 先放设计变量:`--bg:#0e1638; --primary:#4c6fff; --accent:#7b5cff; --card:#ffffff;`。`vite.config.js`:`server.proxy['/api'] = 'http://127.0.0.1:8000'`。根 `.gitignore`:`node_modules/`、`dist/`、`.venv/`、`__pycache__/`、`.env`、`server/.env`。

- [ ] **Step 6: 验证忽略规则并提交**

Run: `git check-ignore server/.env` → 输出该路径(先 `touch server/.env` 验证)。

```bash
git add -A && git commit -m "chore: 前后端项目骨架与健康检查"
```

---

### Task 2: 模拟数据库与 data_store

**Files:**
- Create: `data/techs.json`(20 条)、`data/booths.json`(10 个)、`data/experts.json`(12 人)、`data/departments.json`
- Create: `server/app/data_store.py`、`server/tests/test_data_store.py`

**Interfaces:**
- Produces(后续任务全部依赖,签名固定):
  - `load_library() -> dict`,键 `techs/booths/experts/departments`
  - `save_library(lib: dict) -> None`(Excel 导入写回)
  - `get_tech(lib, tech_id) -> dict | None`、`get_booth(lib, booth_id) -> dict | None`
  - `experts_by_booth(lib, booth_id) -> list[dict]`
  - `hot_tags(lib, limit=8) -> list[dict]`,元素 `{"tag": str, "count": int}` 按次数降序

- [ ] **Step 1: 定死 JSON schema(逐字段照抄)**

```jsonc
// techs.json 元素
{ "id": "T001", "name": "自适应协作机器人系统", "department": "智能制造部",
  "field": "人工智能", "tags": ["机器人", "人工智能", "自动化"],
  "summary": "一句话简介", "core_tech": "协作控制算法",
  "problems": "解决的问题描述", "scenarios": "应用场景描述",
  "advantages": "技术优势", "cases": "落地案例", "booth_id": "A12", "status": "published" }
// booths.json 元素
{ "id": "A12", "name": "智能制造展台", "department": "智能制造部",
  "zone": "AI技术区", "location": "一层东侧", "intro": "…", "x": 20, "y": 15, "w": 12, "h": 8 }
// experts.json 元素
{ "id": "E001", "name": "张老师", "department": "智能制造部", "title": "技术负责人",
  "contact": "内部分机 8001", "specialty": "AI视觉检测", "booth_id": "A12", "schedule": "全程在场" }
// departments.json
["智能制造部", "质量控制部", "能源技术部", "数字化部", "数据智能部", "机器人事业部"]
```

- [ ] **Step 2: 写失败测试** `test_data_store.py`

断言:库可加载且 `len(techs)==20`;每条 tech 的 `booth_id` 在 booths 中、`department` 在 departments 中(引用完整性);T001/T002/T003 名称与展台号与 Global Constraints 逐字一致;六个指定热门标签各 ≥2 条技术;`hot_tags()` 返回按 count 降序且首元素 count ≥ 次元素;`get_tech(lib,"T999")` 返回 `None`。

- [ ] **Step 3: 填充 20 条数据** —— 前 3 条照 Global Constraints 逐字写;其余 17 条由实现者按 schema 虚构,必须覆盖:6 个指定标签各 ≥2 条、≥6 个部门、10 个展台全部有归属部门且位置唯一。`data_store.py` 用 `Path(__file__).parents[2] / "data"` 定位,UTF-8 读写。

- [ ] **Step 4: 跑测试**

Run: `cd server && .venv/Scripts/python -m pytest tests/test_data_store.py -v` → PASS

- [ ] **Step 5: Commit**

```bash
git add data server && git commit -m "feat: 模拟成果库与数据访问层"
```

---

### Task 3: LLM 适配层与 MOCK 开关

**Files:**
- Modify: `server/app/config.py`
- Create: `server/app/llm.py`、`server/.env.example`、`server/tests/test_llm.py`

**Interfaces:**
- Produces:
  - `settings` 新增字段:`llm_base_url: str = ""`、`llm_api_key: str = ""`、`llm_model: str = ""`、`mock_ai: bool = True`;新增方法 `validate_llm_ready()`,在 `mock_ai=False` 且 `api_key` 为空时 `raise RuntimeError("LLM_API_KEY 未配置")`(main.py 启动事件里调用)。
  - `async def complete_json(system: str, user: str, mock: dict) -> dict` —— `mock_ai=True` 时**原样返回 `mock`**;否则 POST `{base_url}/chat/completions`(`response_format={"type":"json_object"}`),解析 `choices[0].message.content` 为 dict 返回。
  - `async def chat_text(messages: list[dict], mock: str) -> str` —— mock 时原样返回 `mock`;否则普通 chat completion 取文本。

- [ ] **Step 1: 写失败测试** `test_llm.py`

```python
import pytest
from app.config import Settings
from app.llm import complete_json

async def test_mock_returns_verbatim(monkeypatch):
    monkeypatch.setattr("app.llm.settings", Settings(mock_ai=True))
    assert await complete_json("s", "u", {"k": 1}) == {"k": 1}

def test_real_mode_requires_key():
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        Settings(mock_ai=False, llm_api_key="").validate_llm_ready()
```

- [ ] **Step 2: 跑测试确认失败** → `AttributeError: ... validate_llm_ready`
- [ ] **Step 3: 实现 config 字段与 llm.py 两个函数**(httpx `AsyncClient`,超时 30s;JSON 解析失败抛 `ValueError("LLM 返回非 JSON")`)。`.env.example` 写入四个变量名与注释,值留空。
- [ ] **Step 4: 跑测试**

Run: `cd server && .venv/Scripts/python -m pytest tests/test_llm.py -v` → PASS

- [ ] **Step 5: Commit**

```bash
git add server && git commit -m "feat: OpenAI 兼容 LLM 适配层与 MOCK 开关"
```

---

### Task 4: 推荐编排与库查询 API

**Files:**
- Create: `server/app/schemas.py`、`server/app/recommend.py`、`server/app/metrics.py`、`server/app/routers/library.py`、`server/tests/test_recommend.py`、`server/tests/test_library_api.py`
- Modify: `server/app/main.py`(挂 router)

**Interfaces:**
- Consumes: Task 2 `load_library/hot_tags/get_booth`、Task 3 `complete_json/settings`。
- Produces(前端与 Task 12 依赖的 HTTP 契约):
  - `POST /api/recommend` body `{"query": str}`(1–200 字)→ `{"query": str, "message": str|null, "cards": [{"rank": int, "tech_id": str, "name": str, "tags": [str], "summary": str, "reason": str, "booth_id": str, "booth_name": str, "department": str}]}`;无匹配时 `cards=[]` 且 `message` 给中文说明。
  - `GET /api/techs` → 全量 `TechFull` 数组;`GET /api/hot-tags` → `hot_tags()` 结果;`GET /api/booths` → booths 数组,每项附 `techs:[{id,name}]` 与 `experts:[{id,name,title}]`。
  - `metrics.py`:`bump_search()`、`search_count() -> int`(进程内存计数)。

- [ ] **Step 1: 写失败测试** `test_recommend.py`(全部在 `MOCK_AI=true` 下跑,库用 Task 2 真实文件)

```python
async def test_mock_recommend_top3(client):
    r = await client.post("/api/recommend", json={"query": "机器人自动化"})
    body = r.json()
    assert [c["name"] for c in body["cards"]][:1] == ["自适应协作机器人系统"]
    assert body["cards"][0]["booth_name"] != ""      # 结构化字段来自库
    assert body["cards"][0]["rank"] == 1

async def test_llm_hallucinated_id_dropped(client, monkeypatch):
    async def fake(system, user, mock):   # LLM 声称返回 T999(库里不存在)
        return {"tech_ids": ["T999"], "reasons": {}}
    monkeypatch.setattr("app.recommend.complete_json", fake)
    monkeypatch.setattr("app.recommend.settings", Settings(mock_ai=False))
    r = (await client.post("/api/recommend", json={"query": "机器人"})).json()
    assert all(c["tech_id"] != "T999" for c in r["cards"])

async def test_garbage_query_empty_not_500(client):
    for q in ["", "!" * 200, "###"]:
        r = await client.post("/api/recommend", json={"query": q})
        assert r.status_code in (200, 422)
        if r.status_code == 200: assert r.json()["cards"] == []
```

`test_library_api.py`:`GET /api/hot-tags` 首项 count ≥ 2;`GET /api/booths` 每项含 techs/experts 数组;`GET /api/techs` 返回 20 条且字段名 snake_case。

- [ ] **Step 2: 跑测试确认失败**(404)
- [ ] **Step 3: 实现**

`recommend.py`:`async def recommend(query: str, lib: dict) -> dict` —— ① 粗排:对 query 与 (name+tags+field+summary+problems+scenarios) 做子串命中与标签重合计分,取前 8;② 候选为空 → 直接返回空结果;③ `mock_ai=True`:取前 3 候选,`reason` 用模板 `f"与「{query}」在{field}方向相关:{problems 截断40字}"`;④ 否则 `complete_json`,system 提示词要求"只准从候选列表选 id、理由只准引用候选字段事实、无合适就返回空数组",返回的 `tech_id` 逐一与候选集求交(丢弃幻觉 id),**卡片全部字段由库重建**,LLM 只贡献 id 顺序与 reason 文案。`bump_search()` 在入口调用。

- [ ] **Step 4: 跑测试**

Run: `cd server && .venv/Scripts/python -m pytest tests/ -v` → 全 PASS

- [ ] **Step 5: Commit**

```bash
git add server && git commit -m "feat: AI 推荐编排与库查询接口"
```

---

### Task 5: 首页视觉还原与推荐交互

**Files:**
- Modify: `web/src/views/HomeView.vue`、`web/src/assets/styles/main.css`
- Create: `web/src/components/SideNav.vue`、`web/src/components/TechCard.vue`、`web/src/api/index.js`

**Interfaces:**
- Consumes: Task 4 的 `POST /api/recommend`、`GET /api/hot-tags`、`GET /api/booths`。
- Produces: `api.js` 导出 `recommend(query)`、`fetchHotTags()`、`fetchBooths()`、`fetchTechs()`、`fetchTech(id)`(本任务用到前三个);`TechCard.vue` props `{card}`(序号取 `card.rank`),emit `detail(tech_id)`、`favorite(tech_id)`。

- [ ] **Step 1: 实现 api 封装与首页结构**

`api.js`:`fetch('/api'+path)` 包装,非 2xx 抛错。`HomeView.vue` 三栏:左 `SideNav`(复用 App 布局,把导航抽成组件)、中央 hero(标题"跨部门创新技术展 / AI 智能推荐助手"、副文案两行、搜索框+智能推荐按钮)、右栏(展台快速导航:缩略 booth 色块 + "点击查看展台地图"链接 → `/map`;热门技术标签:点击填入搜索框;AI 对话入口卡片,本任务先静态)。

- [ ] **Step 2: 推荐结果区**

`TechCard.vue`:白色圆角卡,左侧渐变占位图块(按 `tech_id` 哈希取 6 组蓝紫渐变之一)+ 序号徽章(1/2/3,前三名后不再显示),右上收藏图标(空星,本任务 emit 不落库),中部名称、标签 pill、简介与推荐理由两行、底部"展台号:A12 · 所属部门:xxx",右侧"查看详情 →"按钮,点击 emit `detail` → `router.push('/tech/'+id)`。搜索后:loading 用骨架卡 600ms 淡入;空结果显示 `message` 与建议标签。默认进入页面展示全部 20 条技术的浏览态(不调 recommend)。

- [ ] **Step 3: 浏览器验证**

Run: 两个 dev server 同开,`http://localhost:5173`。
Expected: 与 `docs/AI技术展用户端界面示意图.png` 逐区对比——深蓝紫底、左导航高亮态、hero 文案、搜索框圆角描边、三张推荐卡布局一致;搜索"机器人自动化"出现 ≥3 张卡且第一张为"自适应协作机器人系统";输入"呵呵呵xyz"出现空态文案。

- [ ] **Step 4: Commit**

```bash
git add web && git commit -m "feat: 首页视觉还原与 AI 推荐交互"
```

---

### Task 6: 技术详情页

**Files:**
- Create: `server/app/routers/tech.py`、`server/tests/test_tech_api.py`
- Modify: `server/app/main.py`、`web/src/views/TechDetailView.vue`

**Interfaces:**
- Consumes: Task 2 `get_tech/get_booth/experts_by_booth`。
- Produces: `GET /api/techs/{tech_id}` → `{"tech": TechFull, "booth": booth+location, "experts": [expert…], "suggested_questions": [str×3]}`;404 当 id 不存在。`suggested_questions` 确定性模板:`["{scenarios首句}场景下如何落地?", "与传统方案相比核心优势是什么?", "已有的落地案例效果如何?"]`。

- [ ] **Step 1: 写失败测试** `test_tech_api.py`:`GET /api/techs/T001` 返回 `booth.id=="A12"`、`experts` 非空、`suggested_questions` 长度 3;`GET /api/techs/T999` → 404。
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现 router 与详情页** —— 详情页布局:顶部面包屑(返回首页)、技术名 + 标签 pill 行、三个"直答"信息块(解决什么问题/核心优势与应用场景/去哪个展台找谁——展台块含 `booth_name + location + 展台号` 与"前往展台 →"按钮链到 `/map?booth=A12`,下方专家列表:姓名、职务、专业方向、在场时间)、落地案例块、右下"建议交流问题"卡片(3 条)与收藏按钮(本任务先 emit 空实现)。
- [ ] **Step 4: 跑测试与浏览器验证**

Run: pytest 全绿;`http://localhost:5173/tech/T001`。
Expected: 三个直答块无空字段;展台号 A12 与示意图卡片一致。

- [ ] **Step 5: Commit**

```bash
git add server web && git commit -m "feat: 技术详情页与交流引导"
```

---

### Task 7: 收藏(localStorage)

**Files:**
- Create: `web/src/stores/favorites.js`、`web/src/views/FavoritesView.vue`(替换占位)、`web/src/components/__tests__/favorites.test.js`
- Modify: `TechCard.vue`(接 favorites)、`TechDetailView.vue`(收藏按钮接 store)、`web/vite.config.js`(加 `test` 配置)、`web/package.json`(devDependencies: `vitest`)

**Interfaces:**
- Produces: Pinia store `useFavorites()`:`ids: string[]`(ref)、`has(id) -> bool`、`toggle(id) -> void`;localStorage key 固定 `innovation-favorites`,初值从 storage 读、每次 toggle 写回。

- [ ] **Step 1: 写失败测试**(vitest, jsdom 环境不需要——store 逻辑纯内存 + localStorage stub)

```js
import { describe, it, expect, beforeEach } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useFavorites } from '../../stores/favorites'

describe('favorites', () => {
  beforeEach(() => { localStorage.clear(); setActivePinia(createPinia()) })
  it('toggle 加与去', () => {
    const f = useFavorites()
    f.toggle('T001'); expect(f.has('T001')).toBe(true)
    f.toggle('T001'); expect(f.has('T001')).toBe(false)
  })
  it('刷新后仍在', () => {
    const f = useFavorites(); f.toggle('T001')
    setActivePinia(createPinia())           // 模拟重新初始化
    expect(useFavorites().has('T001')).toBe(true)
  })
})
```

- [ ] **Step 2: 跑测试确认失败** → `npm i -D vitest`,`package.json` 加 `"test": "vitest run"` 后再跑
- [ ] **Step 3: 实现 store 与两处接线** —— 卡片右上角变为实心星(已收藏态);`FavoritesView.vue` 读 ids → `GET /api/techs` 过滤渲染同款 TechCard,空态文案"还没有收藏,去首页看看推荐吧"。
- [ ] **Step 4: 跑测试与浏览器验证**

Run: `npm test` → PASS;浏览器收藏 T001 → 刷新 → 收藏页仍在;取消收藏即时消失。

- [ ] **Step 5: Commit**

```bash
git add web && git commit -m "feat: 收藏清单与本地持久化"
```

---

### Task 8: 展台地图页

**Files:**
- Modify: `web/src/views/BoothMapView.vue`(替换占位)

**Interfaces:**
- Consumes: Task 4 `GET /api/booths`;Task 6 详情页"前往展台"带的 query `?booth=A12`。

- [ ] **Step 1: 实现** —— 顶部展区图例(按 zone 分色);主体 `<svg viewBox="0 0 100 60">`,每 booth 一个 `<rect>`(x/y/w/h)+ 居中展台号文字;点击 booth → 右侧信息面板(`booth_name/zone/location/intro` + 该展台技术列表(点击进详情)+ 专家列表);`?booth=` 参数直接选中并高亮。
- [ ] **Step 2: 浏览器验证**

Run: `http://localhost:5173/map`;从 T001 详情点"前往展台"。
Expected: A12 高亮且面板显示其技术(含"自适应协作机器人系统")与专家;点击其他展台面板切换。

- [ ] **Step 3: Commit**

```bash
git add web && git commit -m "feat: 展台地图与展台信息联动"
```

---

### Task 9: 全部技术页

**Files:**
- Modify: `web/src/views/AllTechView.vue`(替换占位)

**Interfaces:**
- Consumes: Task 4 `GET /api/techs`(一次取全,前端本地筛选——20 条量级不做服务端分页)。

- [ ] **Step 1: 实现** —— 顶部筛选行:部门下拉(来自数据去重)、领域下拉、标签 chip 多选(选中逻辑为 AND);主体为紧凑列表行(名称、部门、标签、展台号、收藏星、查看详情),结果数"共 N 项";筛选为空显示空态。
- [ ] **Step 2: 浏览器验证**

Run: `http://localhost:5173/all`。
Expected: 默认 20 项;选"智能制造部"只剩该部门技术;标签"人工智能"+"机器人"同选时每条都同时含两标签;点击行进详情。

- [ ] **Step 3: Commit**

```bash
git add web && git commit -m "feat: 全部技术浏览与筛选"
```

---

### Task 10: AI 连续对话(简化版)

**Files:**
- Create: `server/app/chat.py`、`server/app/routers/chat.py`、`server/tests/test_chat.py`
- Create: `web/src/components/ChatPanel.vue`、`web/src/stores/chat.js`
- Modify: `server/app/main.py`、`web/src/views/HomeView.vue`(右栏入口接 ChatPanel)

**Interfaces:**
- Consumes: Task 2 `get_tech/experts_by_booth`、Task 3 `chat_text/settings`。
- Produces: `POST /api/chat` body `{"messages": [{"role": "user"|"assistant", "content": str}](≥1 条, ≤20 条), "tech_id": str|null}` → `{"reply": str}`。mock 回复模板:`f"(演示模式)关于「{tech.name}」:{tech.summary}适用场景:{tech.scenarios}。接入真实大模型后,我可以基于已审核资料继续回答。"`(无 `tech_id` 时用通用模板)。真实模式:system 提示词注入"事实边界"约束 + `tech_id` 对应技术的完整 JSON 与专家名单。

- [ ] **Step 1: 写失败测试** `test_chat.py`

```python
async def test_mock_chat_mentions_tech(client):
    r = (await client.post("/api/chat", json={
        "messages": [{"role": "user", "content": "适用什么场景?"}],
        "tech_id": "T001"})).json()
    assert "自适应协作机器人系统" in r["reply"]

async def test_real_prompt_injects_tech_facts(client, monkeypatch):
    seen = {}
    async def fake(messages, mock):
        seen["m"] = messages; return "ok"
    monkeypatch.setattr("app.chat.chat_text", fake)
    monkeypatch.setattr("app.chat.settings", Settings(mock_ai=False))
    await client.post("/api/chat", json={"messages": [{"role": "user", "content": "q"}], "tech_id": "T001"})
    assert "自适应协作机器人系统" in seen["m"][0]["content"]   # 库内事实进了提示词
```

- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现** 后端如上;前端 `ChatPanel.vue`:右栏卡片点击展开为右下角浮动面板(消息气泡列表 + 输入框 + 发送),`chat.js` store 保存会话(含 `tech_id` 上下文——从详情页"有问题?问 AI"按钮进入时携带);历史消息切换技术时提示"已切换话题上下文"。
- [ ] **Step 4: 跑测试与浏览器验证**

Run: pytest 全绿;首页打开对话问"自适应协作机器人系统适用什么场景"。
Expected: mock 回复含技术名与场景句;面板可连续追问。

- [ ] **Step 5: Commit**

```bash
git add server web && git commit -m "feat: AI 连续对话与上下文"
```

---

### Task 11: Excel 导入后端(模板/校验/合并)

**Files:**
- Create: `server/app/importer.py`、`server/app/routers/admin.py`、`server/tests/test_importer.py`
- Modify: `server/app/main.py`

**Interfaces:**
- Consumes: Task 2 `load_library/save_library`。
- Produces:
  - `GET /api/admin/template` → xlsx 文件流,单工作簿三 sheet,表头逐字为:
    技术成果:`技术编号,技术名称,所属部门,技术领域,技术简介,核心技术,解决的问题,应用场景,技术优势,落地案例,展台编号`
    展台:`展台编号,展台名称,所属部门,展区名称,展台位置,展台简介`
    专家:`专家编号,专家姓名,所属部门,职务,联系方式,专业方向,关联展台编号,交流时间`
    每 sheet 附 1 行示例数据(T001 行与库一致)。
  - `POST /api/admin/import/validate`(multipart `file`)→ `{"rows": [{"row_id": int, "sheet": "tech"|"booth"|"expert", "status": "ok"|"error"|"warning", "errors": [str], "data": {…snake_case…}}], "summary": {"ok": int, "error": int, "warning": int}}`。校验规则:必填(技术编号/名称/部门/领域/简介/展台编号;展台编号/名称/部门/位置;专家编号/姓名/部门/关联展台编号)缺失 → error;编号与"合并库"(库内已有 + 本次已解析行)重复 → error;`booth_id` 在合并库不存在 → error;`department` 不在 departments → warning(error 行仍返回 data,便于前端定位)。
  - `POST /api/admin/import/commit` body `{"rows": [validate 返回的 ok 行]}` → `{"added": {"techs": int, "booths": int, "experts": int, "departments": [新增部门名]}, "skipped": int}`;新部门收录进 `departments.json`,`save_library()` 写回。

- [ ] **Step 1: 写失败测试** `test_importer.py`(openpyxl 在内存构造工作簿,不落盘)

```python
def make_row_overrides(**kw): ...   # 帮助函数:合法行 + 覆盖

def test_validate_catches_errors(client):
    wb 中: 行1 合法新科技(T021,展台A12,部门"智能制造部");
           行2 名称缺失;行3 展台编号"Z99";行4 技术编号与行1重复
    r = post("/api/admin/import/validate", files=...).json()
    assert r["summary"]["error"] == 3 and r["rows"][0]["status"] == "ok"

def test_commit_merges_and_new_department(client):
    先 validate(T021, 部门"未来技术部"→warning, 展台A12) → commit 其 ok 行
    assert resp["added"]["techs"] == 1 and resp["added"]["departments"] == ["未来技术部"]
    assert get_tech(load_library(), "T021") is not None     # 已写回 data/
```

(测试需在用例前备份/还原 `data/*.json`,或统一用 `tmp` 指定 `DATA_DIR` 环境变量——实现者二选一,倾向后者:`data_store` 读 `os.environ.get("INNOVATION_DATA_DIR", 默认根data)`。)

- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现 importer 与三个路由**(template 生成用 openpyxl 直接建 Workbook;validate 逐行产出 `row_id` 从 1 递增;commit 前对每行 id 再查一次合并库,重复则计入 `skipped`——防双击)。
- [ ] **Step 4: 跑测试**

Run: `cd server && .venv/Scripts/python -m pytest tests/ -v` → 全 PASS

- [ ] **Step 5: Commit**

```bash
git add server && git commit -m "feat: Excel 三表导入校验与合并"
```

---

### Task 12: 管理后台前端

**Files:**
- Create: `server/tests/test_admin_stats.py`
- Modify: `server/app/routers/admin.py`(加 `GET /api/admin/stats`)、`web/package.json`(`element-plus`)、`web/src/views/admin/AdminHomeView.vue`、`web/src/views/admin/ImportView.vue`、`web/src/main.js`(注册 Element Plus)

**Interfaces:**
- Consumes: Task 4 `metrics.search_count()`、Task 11 三个 admin 接口。
- Produces: `GET /api/admin/stats` → `{"tech_count": int, "booth_count": int, "expert_count": int, "department_count": int, "search_count": int}`。

- [ ] **Step 1: 写失败测试** `GET /api/admin/stats` 各计数与库一致,且连续两次 `POST /api/recommend` 后 `search_count == 2`。
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现两个页面**

`AdminHomeView.vue`(Element Plus):五张统计卡 + "热门技术(TODO 第二阶段)"占位文案。`ImportView.vue`:① "下载模板"按钮(`fetch` blob 存为 `技术成果导入模板.xlsx`);② `el-upload` 手动上传 → validate → `el-table` 预览:status 为 error 的行红色高亮且"确认导入"禁用,warning 行黄色角标列出将新增的部门;③ 确认导入 → commit → `el-result` 成功摘要(新增各计数 + 新部门名);④ 导入成功提示"知识库已更新,前台即可搜索到新成果"。

- [ ] **Step 4: 跑测试与浏览器验证**

Run: pytest 全绿;`/admin/import` 上传含 1 错行的文件。
Expected: 错误行红显、确认按钮禁用;修正后上传成功,`/all` 立即出现新成果。

- [ ] **Step 5: Commit**

```bash
git add server web && git commit -m "feat: 管理后台概览与 Excel 导入界面"
```

---

### Task 13: 评测夹具与运行说明

**Files:**
- Create: `server/tests/eval_queries.json`、`server/scripts/run_eval.py`、`server/tests/test_eval_fixture.py`、`README.md`
- Modify: 无

**Interfaces:**
- Consumes: Task 4 的 `recommend(query: str, lib: dict) -> dict`(Task 4 Step 3 定义,直接函数调用,不经 HTTP;`lib` 来自 `load_library()`)。
- Produces: `python scripts/run_eval.py` 输出每条查询的命中情况表与 `hit@3` 汇总(MOCK 模式验证管道,真实 API 模式度量质量)。

- [ ] **Step 1: 写失败测试** `test_eval_fixture.py`:夹具 ≥12 条;每条含 `query`(非空)与 `expected_tech_ids`(全部存在于库、≥1 个);覆盖六个热门标签各至少 1 条查询。
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 填充夹具与脚本** —— 12 条典型查询覆盖:直述技术方向("机器人自动化")、业务问题式("产线质检太慢想用 AI")、场景式("储能电站怎么管理")、模糊口语式("有没有搞数据大屏的")等;`run_eval.py` 逐条调 `recommend()`,打印 `query / 期望 / 实际前3 / 命中`,汇总 hit@3;`README.md`:启动步骤(venv、uvicorn、npm dev)、`.env` 配置说明、`MOCK_AI` 切换、评测脚本用法、模拟数据说明。
- [ ] **Step 4: 跑测试**

Run: `cd server && .venv/Scripts/python -m pytest tests/ -v && .venv/Scripts/python scripts/run_eval.py` → 测试全绿;评测表 MOCK 模式 hit@3 = 1.0(mock 管道确定性),真实模式留待 API 确定后跑。

- [ ] **Step 5: Commit**

```bash
git add server README.md && git commit -m "test: 推荐评测夹具与运行说明"
```

---

## 任务依赖速览

Task 1 → 2 → 3 → 4 → 5;6、7 依赖 4/5 可并行;8、9 仅依赖 4/5;10 依赖 3/4;11 依赖 2;12 依赖 11;13 依赖 4。串行执行按编号即可。
