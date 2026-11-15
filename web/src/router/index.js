import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import TechDetailView from '../views/TechDetailView.vue'
import BoothMapView from '../views/BoothMapView.vue'
import AllTechView from '../views/AllTechView.vue'
import FavoritesView from '../views/FavoritesView.vue'
import AboutView from '../views/AboutView.vue'
import AdminHomeView from '../views/admin/AdminHomeView.vue'
import ImportView from '../views/admin/ImportView.vue'
import PPTImportView from '../views/admin/PPTImportView.vue'
import LlmConfigView from '../views/admin/LlmConfigView.vue'
import LoginView from '../views/admin/LoginView.vue'
import { ADMIN_TOKEN_KEY } from '../stores/auth'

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
