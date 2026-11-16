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
  <!-- 管理端为浅色工作台底:避免深色 body 上出现低对比度的深色文字 -->
  <div v-if="isStandalone" class="standalone-shell">
    <router-view />
  </div>
  <div v-else class="app-shell">
    <SideNav />
    <main class="page">
      <router-view />
    </main>
  </div>
</template>

<style scoped>
.standalone-shell {
  min-height: 100vh;
  background: linear-gradient(180deg, #f5f7ff 0%, #e9edff 100%);
}
</style>
