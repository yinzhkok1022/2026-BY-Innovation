import { createRouter, createWebHistory } from 'vue-router'
import { ADMIN_TOKEN_KEY } from '../stores/auth'

// 视图全部懒加载:首包只含首页,管理端与二级页面按需分包
const HomeView = () => import('../views/HomeView.vue')
const TechDetailView = () => import('../views/TechDetailView.vue')
const BoothMapView = () => import('../views/BoothMapView.vue')
const AllTechView = () => import('../views/AllTechView.vue')
const FavoritesView = () => import('../views/FavoritesView.vue')
const AboutView = () => import('../views/AboutView.vue')
const AdminHomeView = () => import('../views/admin/AdminHomeView.vue')
const ImportView = () => import('../views/admin/ImportView.vue')
const PPTImportView = () => import('../views/admin/PPTImportView.vue')
const LlmConfigView = () => import('../views/admin/LlmConfigView.vue')
const LoginView = () => import('../views/admin/LoginView.vue')
const NotFoundView = () => import('../views/NotFoundView.vue')

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/tech/:id', name: 'tech-detail', component: TechDetailView },
    { path: '/map', name: 'map', component: BoothMapView },
    { path: '/all', name: 'all', component: AllTechView },
    { path: '/favorites', name: 'favorites', component: FavoritesView },
    { path: '/about', name: 'about', component: AboutView },
    { path: '/login', name: 'admin-login', component: LoginView },
    { path: '/admin', name: 'admin-home', component: AdminHomeView },
    { path: '/admin/import', name: 'admin-import', component: ImportView },
    { path: '/admin/import/ppt', name: 'admin-import-ppt', component: PPTImportView },
    { path: '/admin/llm', name: 'admin-llm', component: LlmConfigView },
    // 深层路由直开/刷新不 404,未知路径统一引导回首页
    { path: '/:pathMatch(.*)*', name: 'not-found', component: NotFoundView },
  ],
})

// 管理后台门禁:未登录一律跳登录页并携带回跳地址
router.beforeEach((to) => {
  if (!to.path.startsWith('/admin')) return true
  let token = ''
  try {
    token = localStorage.getItem(ADMIN_TOKEN_KEY) || ''
  } catch {
    token = ''
  }
  if (!token) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  return true
})

export default router
