<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { clearLibrary, fetchStats } from '../../api/admin'
import { useAuth } from '../../stores/auth'
import AppIcon from '../../components/AppIcon.vue'

const router = useRouter()
const auth = useAuth()
const stats = ref(null)
const loadError = ref(false)
const clearing = ref(false)

const isLibraryEmpty = computed(() => {
  if (!stats.value) return false
  return (
    stats.value.tech_count === 0 &&
    stats.value.booth_count === 0 &&
    stats.value.expert_count === 0 &&
    stats.value.department_count === 0
  )
})

async function loadStats() {
  loadError.value = false
  try {
    stats.value = await fetchStats()
  } catch {
    loadError.value = true
  }
}

async function onClearLibrary() {
  try {
    await ElMessageBox.confirm(
      '将清空全部技术成果、展台、现场专家与部门数据，且不可恢复。确认继续吗？',
      '清空全部数据',
      {
        type: 'warning',
        confirmButtonText: '确认清空',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }

  clearing.value = true
  try {
    stats.value = await clearLibrary()
    ElMessage.success('已清空全部数据，可直接导入新成果')
  } catch (err) {
    ElMessage.error(err.message || '清空失败')
  } finally {
    clearing.value = false
  }
}

onMounted(loadStats)

const cards = [
  { key: 'tech_count', label: '技术成果总数', icon: 'flask', tone: 'blue' },
  { key: 'booth_count', label: '展台数量', icon: 'map', tone: 'violet' },
  { key: 'expert_count', label: '现场专家数量', icon: 'dept', tone: 'sky' },
  { key: 'department_count', label: '部门数量', icon: 'booth', tone: 'emerald' },
  { key: 'search_count', label: '累计搜索次数', icon: 'search', tone: 'amber' },
]

const shortcuts = [
  {
    badge: '批量导入',
    title: 'Excel 成果导入',
    desc: '下载单表标准模板，支持技术成果批量校验、表头识别与原子入库。',
    to: '/admin/import',
    tone: 'blue',
  },
  {
    badge: '智能抽取',
    title: 'PPT / PDF 导入',
    desc: '上传 .pptx 或 .pdf（支持单成果与合集自动拆分），识别文案与图示后人工复核入库。',
    to: '/admin/import/ppt',
    tone: 'violet',
  },
  {
    badge: '网关配置',
    title: '大模型运行时配置',
    desc: '热切换离线 MOCK 演示与 OpenAI 兼容网关，支持密钥脱敏与一键吊销。',
    to: '/admin/llm',
    tone: 'emerald',
  },
]

async function onLogout() {
  await auth.logout()
  router.push('/login')
}
</script>

<template>
  <div class="admin-home">
    <header class="admin-topbar">
      <div class="admin-topbar__left">
        <div class="admin-brand">
          <span class="admin-brand__badge">IE</span>
          <h1>管理后台</h1>
        </div>
        <nav class="admin-nav">
          <router-link to="/admin">概览</router-link>
          <router-link to="/admin/import">Excel 导入</router-link>
          <router-link to="/admin/import/ppt">PPT / PDF 导入</router-link>
          <router-link to="/admin/llm">大模型配置</router-link>
        </nav>
      </div>
      <div class="admin-topbar__right">
        <router-link to="/" class="admin-topbar__link">← 返回前台</router-link>
        <el-link type="danger" @click="onLogout">退出登录</el-link>
      </div>
    </header>

    <div v-if="stats" class="stat-cards">
      <div v-for="card in cards" :key="card.key" class="stat-card">
        <span :class="['stat-card__icon', `stat-card__icon--${card.tone}`]">
          <AppIcon :name="card.icon" :size="20" />
        </span>
        <div>
          <p class="stat-card__value">{{ stats[card.key] }}</p>
          <p class="stat-card__label">{{ card.label }}</p>
        </div>
      </div>
    </div>

    <div v-if="stats" class="admin-maintenance">
      <div class="admin-maintenance__info">
        <strong>数据维护</strong>
        <span>清空后技术成果、展台、现场专家与部门数量均归零，可直接通过 Excel 或 PPT / PDF 导入真实数据。</span>
      </div>
      <el-button
        type="danger"
        plain
        :loading="clearing"
        :disabled="isLibraryEmpty || clearing"
        data-testid="clear-library-btn"
        @click="onClearLibrary"
      >
        {{ isLibraryEmpty ? '数据已清空' : '一键清空数据' }}
      </el-button>
    </div>

    <div v-else-if="loadError" class="admin-home__state">
      <p>统计数据加载失败,请稍后重试。</p>
      <el-button size="small" @click="loadStats">重新加载</el-button>
    </div>

    <div v-else class="admin-home__state">
      <p>加载中…</p>
    </div>

    <section class="admin-shortcuts">
      <router-link
        v-for="item in shortcuts"
        :key="item.to"
        :to="item.to"
        class="shortcut-card"
      >
        <span :class="['shortcut-card__badge', `shortcut-card__badge--${item.tone}`]">{{ item.badge }}</span>
        <h2>{{ item.title }}</h2>
        <p>{{ item.desc }}</p>
        <span class="shortcut-card__go">进入管理 →</span>
      </router-link>
    </section>
  </div>
</template>

<style scoped>
.admin-home {
  max-width: 1100px;
  margin: 0 auto;
  padding: 32px 24px 48px;
  color: var(--ink-600);
}

.admin-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 16px;
  background: var(--card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  padding: 14px 20px;
  margin-bottom: 24px;
  box-shadow: var(--shadow-sm);
}

.admin-topbar__left {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 22px;
}

.admin-brand {
  display: flex;
  align-items: center;
  gap: 10px;
}

.admin-brand__badge {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  background: var(--grad-primary);
  color: #fff;
  font-size: 12px;
  font-weight: 800;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.admin-brand h1 {
  color: var(--ink-900);
  font-size: 18px;
  font-weight: 700;
}

.admin-nav {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 13.5px;
}

.admin-nav a {
  padding: 6px 12px;
  border-radius: 9px;
  color: var(--ink-600);
  text-decoration: none;
  font-weight: 500;
  transition: background 0.18s, color 0.18s;
}

.admin-nav a:hover {
  background: var(--surface-soft);
  color: var(--ink-900);
}

.admin-nav a.router-link-exact-active {
  background: #eef1ff;
  color: var(--primary);
  font-weight: 600;
}

.admin-topbar__right {
  display: flex;
  align-items: center;
  gap: 16px;
}

.admin-topbar__link {
  color: var(--brand-purple);
  text-decoration: none;
  font-size: 13.5px;
  font-weight: 500;
}

.admin-topbar__link:hover {
  text-decoration: underline;
}

.stat-cards {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
}

.stat-card {
  background: var(--card);
  border: 1px solid var(--border-subtle);
  border-radius: 16px;
  padding: 18px;
  display: flex;
  align-items: center;
  gap: 14px;
  box-shadow: var(--shadow-sm);
  transition: transform 0.2s var(--ease-out), box-shadow 0.2s;
}

.stat-card:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.stat-card__icon {
  width: 42px;
  height: 42px;
  border-radius: 12px;
  color: #fff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.stat-card__icon--blue { background: linear-gradient(135deg, #4c6fff, #6366f1); }
.stat-card__icon--violet { background: linear-gradient(135deg, #7b5cff, #a855f7); }
.stat-card__icon--sky { background: linear-gradient(135deg, #0ea5e9, #3b82f6); }
.stat-card__icon--emerald { background: linear-gradient(135deg, #10b981, #059669); }
.stat-card__icon--amber { background: linear-gradient(135deg, #f59e0b, #ea580c); }

.stat-card__value {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 24px;
  font-weight: 800;
  color: var(--ink-900);
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
}

.stat-card__label {
  margin-top: 4px;
  font-size: 12.5px;
  color: var(--ink-500);
}

.admin-home__state {
  background: var(--card);
  border: 1px solid var(--border-subtle);
  border-radius: 16px;
  padding: 40px 24px;
  text-align: center;
  color: var(--ink-500);
}

.admin-maintenance {
  margin-top: 16px;
  background: var(--card);
  border: 1px solid var(--border-subtle);
  border-radius: 16px;
  padding: 16px 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px 18px;
  box-shadow: var(--shadow-sm);
}

.admin-maintenance__info {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 6px 12px;
}

.admin-maintenance__info strong {
  color: var(--ink-900);
  font-size: 14.5px;
}

.admin-maintenance__info span {
  font-size: 13px;
  color: var(--ink-500);
}

.admin-shortcuts {
  margin-top: 24px;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.shortcut-card {
  display: flex;
  flex-direction: column;
  background: var(--card);
  border: 1px solid var(--border-subtle);
  border-radius: 18px;
  padding: 22px;
  text-decoration: none;
  box-shadow: var(--shadow-sm);
  transition: transform 0.22s var(--ease-out), box-shadow 0.22s, border-color 0.22s;
}

.shortcut-card:hover {
  transform: translateY(-2px);
  border-color: var(--border-strong);
  box-shadow: var(--shadow-md);
}

.shortcut-card__badge {
  align-self: flex-start;
  padding: 3px 10px;
  border-radius: 8px;
  font-size: 11.5px;
  font-weight: 600;
}

.shortcut-card__badge--blue { background: #edf1ff; color: var(--primary); }
.shortcut-card__badge--violet { background: #f3ecff; color: var(--accent); }
.shortcut-card__badge--emerald { background: #e8fbf3; color: #059669; }

.shortcut-card h2 {
  margin-top: 12px;
  font-size: 16px;
  font-weight: 700;
  color: var(--ink-900);
}

.shortcut-card p {
  margin-top: 8px;
  font-size: 13px;
  line-height: 1.65;
  color: var(--ink-500);
  flex: 1;
}

.shortcut-card__go {
  margin-top: 14px;
  font-size: 13px;
  font-weight: 600;
  color: var(--brand-purple);
}

@media (max-width: 960px) {
  .stat-cards {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .admin-shortcuts {
    grid-template-columns: 1fr;
  }
}
</style>
