import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import TechDetailView from '../views/TechDetailView.vue'
import BoothMapView from '../views/BoothMapView.vue'
import AllTechView from '../views/AllTechView.vue'
import FavoritesView from '../views/FavoritesView.vue'
import AboutView from '../views/AboutView.vue'
import AdminHomeView from '../views/admin/AdminHomeView.vue'
import ImportView from '../views/admin/ImportView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/tech/:id', name: 'tech-detail', component: TechDetailView },
    { path: '/map', name: 'map', component: BoothMapView },
    { path: '/all', name: 'all', component: AllTechView },
    { path: '/favorites', name: 'favorites', component: FavoritesView },
    { path: '/about', name: 'about', component: AboutView },
    { path: '/admin', name: 'admin-home', component: AdminHomeView },
    { path: '/admin/import', name: 'admin-import', component: ImportView },
  ],
})

export default router
