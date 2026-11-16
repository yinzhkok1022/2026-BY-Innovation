<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { fetchStats } from '../../api/admin'
import { useAuth } from '../../stores/auth'

const router = useRouter()
const auth = useAuth()
const stats = ref(null)
const loadError = ref(false)

async function loadStats() {
  loadError.value = false
  try {
    stats.value = await fetchStats()
  } catch {
    loadError.value = true
  }
}

onMounted(loadStats)

const cards = [
  { key: 'tech_count', label: '技术成果总数', icon: '🧪' },
  { key: 'booth_count', label: '展台数量', icon: '📍' },
  { key: 'expert_count', label: '专家数量', icon: '🧑‍🔬' },
  { key: 'department_count', label: '部门数量', icon: '🏢' },
  { key: 'search_count', label: '累计搜索次数', icon: '🔍' },
]

async function onLogout() {
  await auth.logout()
  router.push('/login')
}
</script>

<template>
  <div class="admin-home">
    <header class="admin-header">
      <div class="admin-header__left">
        <h1>管理后台</h1>
        <nav class="admin-nav">
          <router-link to="/admin">概览</router-link>
          <router-link to="/admin/import">Excel 全表导入</router-link>
          <router-link to="/admin/import/ppt">PPT 导入</router-link>
          <router-link to="/admin/llm">大模型配置</router-link>
        </nav>
      </div>
      <div class="admin-header__right">
        <router-link to="/" class="admin-header__link">← 返回前台</router-link>
        <el-link type="danger" @click="onLogout">退出登录</el-link>
      </div>
    </header>

    <div v-if="stats" class="stat-cards">
      <div v-for="card in cards" :key="card.key" class="stat-card">
        <span class="stat-card__icon">{{ card.icon }}</span>
        <div>
          <p class="stat-card__value">{{ stats[card.key] }}</p>
          <p class="stat-card__label">{{ card.label }}</p>
        </div>
      </div>
    </div>

    <div v-else-if="loadError" class="admin-home__error">
      <p>统计数据加载失败,请稍后重试。</p>
      <el-button size="small" @click="loadStats">重新加载</el-button>
    </div>

    <div v-else class="admin-home__error">
      <p>加载中…</p>
    </div>

    <section class="admin-home__todo">
      <h2>热门技术排行</h2>
      <p>TODO 第二阶段:基于真实搜索与浏览行为统计热门技术。</p>
    </section>
  </div>
</template>

<style scoped>
.admin-home {
  max-width: 1080px;
  margin: 0 auto;
  padding: 40px 24px;
  color: #4a5580;
}

.admin-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 28px;
}

.admin-header h1 {
  color: #1f2a55;
  font-size: 24px;
}

.admin-header__left {
  display: flex;
  align-items: baseline;
  gap: 22px;
}

.admin-header__right {
  display: flex;
  align-items: center;
  gap: 16px;
}

.admin-nav {
  display: flex;
  gap: 14px;
  font-size: 14px;
}

.admin-nav a {
  color: #4a5580;
  text-decoration: none;
}

.admin-nav a.router-link-active {
  color: #6d5bd0;
  font-weight: 600;
}

.admin-header__link {
  color: #6d5bd0;
  text-decoration: none;
  font-size: 14px;
}

.stat-cards {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 14px;
}

.stat-card {
  background: #fff;
  border-radius: 14px;
  padding: 18px;
  display: flex;
  align-items: center;
  gap: 12px;
  box-shadow: 0 2px 10px rgba(30, 45, 110, 0.08);
}

.stat-card__icon {
  font-size: 26px;
}

.stat-card__value {
  font-size: 24px;
  font-weight: 800;
  color: #2b3a8f;
  line-height: 1.1;
}

.stat-card__label {
  font-size: 13px;
  color: #7a85a8;
}

.admin-home__todo {
  margin-top: 28px;
  background: #fff;
  border-radius: 14px;
  padding: 22px;
  color: #7a85a8;
}

.admin-home__todo h2 {
  font-size: 16px;
  color: #1f2a55;
  margin-bottom: 8px;
}
</style>
