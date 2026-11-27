<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
// 管理后台与登录页保持独立的浅色 PC 工作台布局,不套用电子屏深色壳
const isStandalone = computed(
  () => route.path.startsWith('/admin') || route.path === '/login',
)
</script>

<template>
  <div v-if="isStandalone" class="standalone-shell">
    <router-view />
  </div>
  <div v-else class="kiosk-shell">
    <router-view />
  </div>
</template>

<style scoped>
.standalone-shell {
  min-height: 100vh;
  background: linear-gradient(180deg, #f5f7ff 0%, #e9edff 100%);
  color: var(--ink-900);
}
</style>
