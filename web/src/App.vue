<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const isAdmin = computed(() => route.path.startsWith('/admin'))

const navItems = [
  { label: '智能推荐', to: '/' },
  { label: '展台地图', to: '/map' },
  { label: '全部技术', to: '/all' },
  { label: '我的收藏', to: '/favorites' },
  { label: '关于我们', to: '/about' },
]
</script>

<template>
  <router-view v-if="isAdmin" />
  <div v-else class="app-shell">
    <aside class="side-nav">
      <div class="side-nav__brand">创新技术展</div>
      <nav class="side-nav__menu">
        <router-link v-for="item in navItems" :key="item.to" :to="item.to" class="side-nav__item">
          {{ item.label }}
        </router-link>
      </nav>
      <div class="side-nav__slogan">探索创新 连接未来</div>
    </aside>
    <main class="page">
      <router-view />
    </main>
  </div>
</template>
