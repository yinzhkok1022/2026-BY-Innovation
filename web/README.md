# web/ — 参观端 + 管理后台前端

Vue 3 + Vite + Vue Router + Pinia。参观端为手写 CSS 还原示意图的科技蓝紫风格;
Element Plus 仅用于管理后台表单/表格与全局消息。

## 目录

```
src/
  api/        统一请求层(client.js:超时/错误状态码/401 处理;index/chat/auth/admin 为接口封装)
  views/      参观端页面 + admin/ 管理后台页面(全部懒加载)
  components/ TechCard / ChatPanel / BoothMiniMap / SideNav
  stores/     Pinia:收藏(localStorage)/ 对话(会话代数防竞态、消息限长)/ 管理端鉴权
  router/     路由 + /admin 登录守卫 + catch-all 404
  assets/     图片素材与全局样式(main.css)
```

## 命令

```bash
npm install
npm run dev        # 开发服务器 5173,/api 代理到 8000(见 vite.config.js)
npm test           # vitest 单测
npm run build      # 产物 dist/(后端检测到即自动托管,SPA 回退)
npm run e2e        # Playwright 端到端看护(自动拉起隔离后端,不碰仓库种子数据)
```

## 约定

- 所有请求走相对路径 `/api/...`,不要写绝对 localhost URL;
- 页面数据加载统一「loading / error+重试 / 数据」三态,竞态用请求序号守卫(见 HomeView、TechDetailView);
- e2e 与种子数据耦合的断言从 API 运行时取基线,不要硬编码数量。

后端与数据说明见仓库根 `README.md` 与 `data/README.md`。
