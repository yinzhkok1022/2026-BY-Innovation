<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import SideNav from './components/SideNav.vue'

const route = useRoute()
// 管理后台与登录页都是独立布局,不带前台侧边栏
const isStandalone = computed(
  () => route.path.startsWith('/admin') || route.path === '/login',
)
</script>

<template>
  <router-view v-if="isStandalone" />
  <div v-else class="app-shell">
    <SideNav />
    <main class="page">
      <router-view />
    </main>
  </div>
</template>
