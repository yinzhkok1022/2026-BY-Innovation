import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import './assets/styles/main.css'
import App from './App.vue'
import router from './router'

const app = createApp(App)

// 全局异常兜底(检视报告 P1-11):组件树内未捕获异常与游离 Promise 拒绝
// 统一记录(保留堆栈),避免静默失败导致白屏后无从诊断
app.config.errorHandler = (err, _instance, info) => {
  console.error('[vue-error]', info, err)
}
window.addEventListener('unhandledrejection', (event) => {
  console.error('[unhandledrejection]', event.reason)
})

// pinia 必须先于 router 安装:路由守卫(/admin* 门禁)内部会取 auth store
app.use(createPinia())
app.use(router)
app.use(ElementPlus)
app.mount('#app')
