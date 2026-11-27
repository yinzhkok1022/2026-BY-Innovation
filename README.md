# 2026 跨部门创新技术展 · AI 智能导航平台(高保真原型)

参观者用自然语言描述需求,后端把需求 + 模拟成果库交给 LLM(OpenAI 兼容,`MOCK_AI` 可切)做真实推荐;
前端还原首页示意图,并提供技术详情、展台地图、全部技术、收藏、AI 连续对话与管理后台 Excel 导入闭环。

- 设计文档:`docs/superpowers/specs/2026-11-14-ai-expo-prototype-design.md`
- 实施计划:`docs/superpowers/plans/2026-11-14-ai-expo-prototype.md`

## 目录结构

```
web/       Vue 3 + Vite 前端(参观端 + 管理后台)
server/    FastAPI 后端(LLM 适配、推荐编排、库查询、导入、评测)
data/      模拟成果库 JSON(20 条技术 / 10 个展台 / 12 位专家 / 部门字典)
```

## 启动步骤

### 后端(Python ≥ 3.10)

```bash
cd server
python -m venv .venv
.venv/Scripts/pip install --require-hashes -r requirements-dev.lock   # Linux/macOS: .venv/bin/pip
.venv/Scripts/uvicorn app.main:app --port 8000  # Linux/macOS: .venv/bin/uvicorn
```

- 依赖分两层:`requirements*.txt`(宽松版本约束,供升级时调整)+ `constraints.txt`(全量精确版本)+ `requirements.lock` / `requirements-dev.lock`(带 SHA256 哈希的锁文件,`--require-hashes` 安装,防供应链篡改)。
- 生产部署只装运行时依赖:`pip install --require-hashes -r requirements.lock`(pytest 等测试依赖在 `requirements-dev.lock`)。
- 版本升级流程:改 `requirements*.txt` → `pip-compile ... -c constraints.txt --generate-hashes -o requirements*.lock` 重新生成锁文件。
- CI(GitHub Actions,`.github/workflows/ci.yml`):Python 3.10/3.12/3.14 矩阵跑 pytest,Node 20/22 跑 vitest 与构建,通过后跑 Playwright e2e。

健康检查:<http://127.0.0.1:8000/api/health>

### 前端(Node ≥ 20)

```bash
cd web
npm install
npm run dev
```

打开 <http://localhost:5173>(`/api` 已代理到 8000,无需额外配置)。

## LLM 配置与 MOCK 开关

复制 `server/.env.example` 为 `server/.env`(该文件已被 gitignore,不要提交):

```ini
MOCK_AI=true          # true=完全离线演示,不调用真实 LLM;false=真实调用
LLM_BASE_URL=         # OpenAI 兼容接口地址,支持内网固定 IP(如 http://10.x.x.x:8000/v1)或公网域名
LLM_API_KEY=          # 公司批准的 API Key(内网无鉴权自部署模型可填占位值如 EMPTY)
LLM_MODEL=            # 模型名称
LLM_ALLOW_PRIVATE_NETWORK=true  # 默认放行公司内网私有 IP 直连(云元数据/链路本地始终拦截)
LLM_ALLOWED_HOSTS=    # 可选主机/CIDR 白名单(如 10.10.20.30,127.0.0.1);非空时仅放行白名单
LLM_VERIFY_SSL=true   # 内网自签名 HTTPS 证书可设为 false(也可在管理后台界面切换)
LLM_PROXY_MODE=auto   # auto=固定IP/内网直连+公网走系统代理(失败自动回退直连);direct=始终直连;system=始终走代理
```

- `MOCK_AI=true`(默认):推荐/对话返回预设结果,任何时刻都可点击演示。
- `MOCK_AI=false` 但未配置 `LLM_API_KEY`:后端启动时直接报错,不会静默降级。
- LLM 只负责"选哪些技术 + 推荐理由文案";展台、部门、专家等结构化事实一律读自 `data/` JSON,
  LLM 返回的未知编号会被丢弃(防幻觉)。

## 评测脚本

```bash
cd server
.venv/Scripts/python scripts/run_eval.py
```

逐条输出 12 条典型查询的 期望命中 / 实际前3 / 命中结果,并汇总 `hit@3`。
MOCK 模式用于验证推荐管道确定性(预期 100%);真实 LLM 模式用于度量推荐质量、迭代提示词。

## 测试

```bash
cd server && .venv/Scripts/python -m pytest tests/ -v   # 后端 109 项测试
cd web && npm test                                      # 前端收藏 store(vitest)
cd web && npm run e2e                                   # 浏览器端到端看护测试(Playwright,36 项)
cd web && npm run e2e:headed                            # 有头模式观察执行过程
cd web && npm run e2e:report                            # 打开 HTML 报告
```

### 端到端看护测试(`web/e2e/`)

用真实浏览器(本机 Chrome,`channel: 'chrome'`)覆盖全部功能点:

| 文件 | 看护内容 |
| --- | --- |
| `home.spec.ts` | 首页浏览态、智能推荐(骨架→结果/理由/序号)、空输入拦截、热门标签、卡片收藏与跳转 |
| `tech-detail.spec.ts` | 详情四段信息、建议问题、收藏切换与持久化、未找到提示、前往展台 |
| `chat.spec.ts` | AI 连续对话:话题上下文、追问、清空、收起、全局对话、空消息拦截 |
| `map.spec.ts` | 展台地图:10 展台/分区图例、点击切换、`?booth=` 直达、面板跳详情 |
| `all-tech.spec.ts` | 部门/领域筛选、标签 AND 多选、清空筛选、无结果空态、行跳转 |
| `favorites.spec.ts` | 收藏闭环:空态 → 收集 → 取消 → 持久化 |
| `admin-import.spec.ts` | 管理后台统计卡、模板下载、非法文件拦截、错误行与提交禁用、有效导入三步闭环(校验→提交→前台可搜) |
| `admin-llm.spec.ts` | 登录门禁(未登录跳转)、大模型配置页掩码回显与保存闭环 |

- 未启动前后端时会自动拉起(见 `playwright.config.ts` 的 `webServer`),已启动则复用。
- 导入用例写隔离数据目录:globalSetup 先把种子 `data/` 复制到 `server/.e2e-data/`,后端以 `INNOVATION_DATA_DIR` 指向它启动,仓库种子数据不会被改动;用例前备份、用例后还原隔离目录,可重复执行。
- CI 无 Chrome 时,把配置中的 `channel: 'chrome'` 改为 `'chromium'` 并执行 `npx playwright install chromium`。

## 构建与部署

单机生产部署 = 前端构建 + 后端静态托管,一个 uvicorn 进程即可跑通:

```bash
cd web && npm ci && npm run build     # 产物输出到 web/dist/
cd server && .venv/Scripts/uvicorn app.main:app --port 8000 --workers 1
```

- 后端检测到 `web/dist/` 存在时自动托管:非 `/api` 路径命中文件则返回文件,否则回退 `index.html`(深层路由如 `/tech/T001` 直开/刷新不 404)。
- 健康检查探活:`GET /api/health`。
- 管理后台口令:对外部署前用 `python scripts/hash_password.py` 生成 `ADMIN_PASSWORD_HASH` 写入 `server/.env`(pbkdf2 哈希存储,配置后可删除明文 `ADMIN_PASSWORD`);登录会话为 HMAC 签名 token(重启不失效、多 worker 验证一致),仅登出吊销名单为进程内存态,单 worker 部署可完全避免。

## 模拟数据说明

`data/` 下四个 JSON 文件由后端启动加载,管理后台 Excel 导入合并后写回:

- `techs.json`:20 条技术成果,T001–T003 的名称/标签/展台号/部门与示意图一致(简介文案以 `data/techs.json` 为准)
- `booths.json`:10 个展台(含展台地图 SVG 坐标 x/y/w/h;导入的新展台按底部占位行自动排布,分批导入不重叠)
- `experts.json`:12 位驻场专家
- `departments.json`:部门字典(导入新部门会自动收录)

测试需要隔离数据目录时,设置环境变量 `INNOVATION_DATA_DIR` 指向副本目录即可。
