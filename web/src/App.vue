<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import SideNav from './components/SideNav.vue'

const route = useRoute()
const isAdmin = computed(() => route.path.startsWith('/admin'))
</script>

<template>
  <router-view v-if="isAdmin" />
  <div v-else class="app-shell">
    <SideNav />
    <main class="page">
      <router-view />
    </main>
  </div>
</template>
