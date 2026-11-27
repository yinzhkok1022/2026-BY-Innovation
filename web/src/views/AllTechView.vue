<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { fetchTechs } from '../api'
import AppIcon from '../components/AppIcon.vue'

const router = useRouter()

const allTechs = ref([])
const department = ref('')
const field = ref('')
const selectedTags = ref([])
const loading = ref(true)
const loadError = ref(false)

async function load() {
  loading.value = true
  loadError.value = false
  try {
    allTechs.value = await fetchTechs()
  } catch {
    loadError.value = true
  } finally {
    loading.value = false
  }
}

onMounted(load)

const departments = computed(() => [...new Set(allTechs.value.map((t) => t.department))])
const fields = computed(() => [...new Set(allTechs.value.map((t) => t.field))])
const allTags = computed(() => [...new Set(allTechs.value.flatMap((t) => t.tags))])

const filtered = computed(() =>
  allTechs.value.filter((tech) => {
    if (department.value && tech.department !== department.value) return false
    if (field.value && tech.field !== field.value) return false
    return selectedTags.value.every((tag) => tech.tags.includes(tag))
  }),
)

function toggleTag(tag) {
  const index = selectedTags.value.indexOf(tag)
  if (index >= 0) selectedTags.value.splice(index, 1)
  else selectedTags.value.push(tag)
}

function resetFilters() {
  department.value = ''
  field.value = ''
  selectedTags.value = []
}
</script>

<template>
  <div class="kiosk-subpage all-tech">
    <div class="kiosk-subpage__inner">
      <div class="kiosk-subpage__topbar">
        <router-link to="/" class="kiosk-back-btn">
          <AppIcon name="chevron-left" :size="18" />
          <span>返回撮合首页</span>
        </router-link>
        <p class="all-tech__count">共 {{ filtered.length }} 项</p>
      </div>

      <div class="all-tech__head">
        <h1 class="all-tech__title">全部技术</h1>
        <p class="all-tech__subtitle">按部门、领域与多标签组合快速检索展会全部创新技术成果</p>
      </div>

      <section class="filter-card kiosk-glass">
        <div class="filter-bar">
          <select v-model="department" class="filter-bar__select" aria-label="按部门筛选">
            <option value="">全部部门</option>
            <option v-for="d in departments" :key="d" :value="d">{{ d }}</option>
          </select>
          <select v-model="field" class="filter-bar__select" aria-label="按领域筛选">
            <option value="">全部领域</option>
            <option v-for="f in fields" :key="f" :value="f">{{ f }}</option>
          </select>
          <button class="filter-bar__reset" @click="resetFilters">清空筛选</button>
        </div>

        <div class="filter-tags">
          <button
            v-for="tag in allTags"
            :key="tag"
            :class="['filter-tags__chip', { 'filter-tags__chip--on': selectedTags.includes(tag) }]"
            @click="toggleTag(tag)"
          >{{ tag }}</button>
        </div>
      </section>

      <div v-if="loading" class="all-tech__empty kiosk-glass">加载中…</div>

      <div v-else-if="loadError" class="all-tech__empty kiosk-glass">
        <p>技术列表加载失败,请稍后重试。</p>
        <button class="all-tech__retry" @click="load">重新加载</button>
      </div>

      <div v-else-if="filtered.length === 0" class="all-tech__empty kiosk-glass">
        没有符合筛选条件的技术成果,试试放宽条件。
      </div>

      <ul v-else class="tech-rows">
        <li v-for="tech in filtered" :key="tech.id" class="tech-row kiosk-glass">
          <span
            class="tech-row__name"
            role="button"
            tabindex="0"
            @click="router.push('/tech/' + encodeURIComponent(tech.id))"
            @keydown.enter="router.push('/tech/' + encodeURIComponent(tech.id))"
          >{{ tech.name }}</span>
          <span class="tech-row__dept">{{ tech.department }}</span>
          <span class="tech-row__tags">
            <span v-for="tag in tech.tags" :key="tag" class="kiosk-tag">{{ tag }}</span>
          </span>
          <span class="tech-row__booth">{{ tech.booth_id }}</span>
          <button class="tech-row__detail" @click="router.push('/tech/' + encodeURIComponent(tech.id))">
            查看详情
          </button>
        </li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.all-tech__head {
  margin-bottom: 18px;
}

.all-tech__title {
  font-size: 28px;
  font-weight: 800;
  color: #ffffff;
}

.all-tech__subtitle {
  margin-top: 6px;
  font-size: 14.5px;
  color: var(--kiosk-text-3);
}

.all-tech__count {
  padding: 8px 18px;
  border-radius: 999px;
  background: rgba(14, 165, 233, 0.2);
  border: 1px solid rgba(56, 189, 248, 0.4);
  font-size: 14.5px;
  font-weight: 700;
  color: var(--kiosk-cyan);
}

.filter-card {
  padding: 20px 22px;
  margin-bottom: 20px;
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 16px;
}

.filter-bar__select {
  min-height: 46px;
  background: rgba(9, 22, 54, 0.86);
  color: #ffffff;
  border: 1.5px solid rgba(56, 189, 248, 0.34);
  border-radius: 12px;
  padding: 0 16px;
  font-size: 15px;
  font-weight: 500;
  min-width: 176px;
  outline: none;
}

.filter-bar__select:focus {
  border-color: var(--kiosk-cyan);
}

.filter-bar__select option {
  background: #0b193d;
  color: #ffffff;
}

.filter-bar__reset {
  min-height: 46px;
  border: 1.5px solid rgba(96, 165, 250, 0.36);
  background: rgba(18, 42, 92, 0.72);
  color: #e2eeff;
  border-radius: 12px;
  padding: 0 20px;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
}

.filter-bar__reset:hover {
  border-color: var(--kiosk-cyan);
  background: rgba(34, 211, 238, 0.2);
}

.filter-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.filter-tags__chip {
  min-height: 40px;
  border: 1px solid rgba(96, 165, 250, 0.28);
  background: rgba(13, 30, 68, 0.78);
  color: var(--kiosk-text-2);
  border-radius: 999px;
  padding: 0 16px;
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.18s;
}

.filter-tags__chip:hover {
  border-color: var(--kiosk-cyan);
  color: #ffffff;
}

.filter-tags__chip--on {
  background: var(--kiosk-grad-cta);
  border-color: transparent;
  color: #ffffff;
  font-weight: 700;
  box-shadow: 0 4px 16px rgba(37, 99, 235, 0.42);
}

.all-tech__empty {
  padding: 58px 24px;
  text-align: center;
  color: var(--kiosk-text-2);
  font-size: 16px;
}

.all-tech__retry {
  margin-top: 16px;
  min-height: 46px;
  padding: 0 26px;
  border: none;
  border-radius: 999px;
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  font-size: 15px;
  font-weight: 700;
  cursor: pointer;
}

.tech-rows {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.tech-row {
  display: flex;
  align-items: center;
  gap: 16px;
  border-radius: 16px;
  padding: 16px 20px;
  transition: transform 0.18s var(--ease-out), border-color 0.2s;
}

.tech-row:hover {
  transform: translateY(-1px);
  border-color: var(--kiosk-sky);
}

.tech-row__name {
  width: 240px;
  flex-shrink: 0;
  color: #ffffff;
  font-weight: 700;
  font-size: 16px;
  cursor: pointer;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tech-row__name:hover {
  color: var(--kiosk-cyan);
}

.tech-row__dept {
  width: 118px;
  flex-shrink: 0;
  font-size: 14px;
  color: #93c5fd;
}

.tech-row__tags {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.tech-row__booth {
  min-width: 56px;
  flex-shrink: 0;
  text-align: center;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 13.5px;
  font-weight: 800;
  color: var(--kiosk-cyan);
  background: rgba(8, 145, 178, 0.24);
  border: 1px solid rgba(34, 211, 238, 0.34);
  padding: 5px 10px;
  border-radius: 8px;
}

.tech-row__detail {
  flex-shrink: 0;
  min-height: 42px;
  border: 1.5px solid rgba(56, 189, 248, 0.45);
  background: rgba(18, 42, 92, 0.72);
  color: #eaf4ff;
  border-radius: 999px;
  padding: 0 18px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}

.tech-row__detail:hover {
  background: var(--kiosk-grad-cta);
  border-color: transparent;
}

@media (max-width: 820px) {
  .tech-row {
    flex-wrap: wrap;
    gap: 10px;
  }

  .tech-row__name {
    width: 100%;
  }
}
</style>
