<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { fetchTechs } from '../api'
import { useFavorites } from '../stores/favorites'

const router = useRouter()
const favorites = useFavorites()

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
    // 标签多选为 AND:每条技术需同时包含所有选中标签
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
  <div class="all-tech">
    <h1>全部技术</h1>

    <div class="filter-bar">
      <select v-model="department" class="filter-bar__select">
        <option value="">全部部门</option>
        <option v-for="d in departments" :key="d" :value="d">{{ d }}</option>
      </select>
      <select v-model="field" class="filter-bar__select">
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

    <p class="all-tech__count">共 {{ filtered.length }} 项</p>

    <p v-if="loading" class="all-tech__empty">加载中…</p>

    <div v-else-if="loadError" class="all-tech__empty">
      <p>技术列表加载失败,请稍后重试。</p>
      <button class="all-tech__retry" @click="load">重新加载</button>
    </div>

    <p v-else-if="filtered.length === 0" class="all-tech__empty">没有符合筛选条件的技术成果,试试放宽条件。</p>

    <ul v-else class="tech-rows">
      <li v-for="tech in filtered" :key="tech.id" class="tech-row">
        <span
          class="tech-row__name"
          role="button"
          tabindex="0"
          @click="router.push('/tech/' + encodeURIComponent(tech.id))"
          @keydown.enter="router.push('/tech/' + encodeURIComponent(tech.id))"
        >{{ tech.name }}</span>
        <span class="tech-row__dept">{{ tech.department }}</span>
        <span class="tech-row__tags">
          <span v-for="tag in tech.tags" :key="tag" class="tag-pill">{{ tag }}</span>
        </span>
        <span class="tech-row__booth">{{ tech.booth_id }}</span>
        <button
          class="tech-row__fav"
          :title="favorites.has(tech.id) ? '取消收藏' : '收藏'"
          @click="favorites.toggle(tech.id)"
        >
          <svg viewBox="0 0 24 24" :class="['row-fav-icon', { 'row-fav-icon--on': favorites.has(tech.id) }]">
            <path d="M12 4l2.4 4.9 5.4.8-3.9 3.8.9 5.4-4.8-2.5-4.8 2.5.9-5.4L4.2 9.7l5.4-.8z" />
          </svg>
        </button>
        <button class="tech-row__detail" @click="router.push('/tech/' + encodeURIComponent(tech.id))">查看详情</button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.all-tech {
  color: #b9c2ea;
}

.all-tech h1 {
  color: #ffffff;
  font-size: 24px;
  margin-bottom: 16px;
}

.filter-bar {
  display: flex;
  gap: 12px;
  margin-bottom: 12px;
}

.filter-bar__select {
  background: var(--card);
  color: #1f2a55;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 10px;
  padding: 9px 14px;
  font-size: 14px;
  min-width: 140px;
}

.filter-bar__reset {
  border: 1px solid rgba(255, 255, 255, 0.25);
  background: transparent;
  color: #9fb0ea;
  border-radius: 10px;
  padding: 9px 16px;
  font-size: 14px;
  cursor: pointer;
}

.filter-bar__reset:hover {
  background: rgba(255, 255, 255, 0.1);
}

.filter-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 16px;
}

.filter-tags__chip {
  border: 1px solid rgba(255, 255, 255, 0.2);
  background: transparent;
  color: #b9c2ea;
  border-radius: 999px;
  padding: 6px 14px;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s;
}

.filter-tags__chip--on {
  background: linear-gradient(90deg, var(--primary), var(--accent));
  border-color: transparent;
  color: #fff;
}

.all-tech__count {
  font-size: 13px;
  color: #6c7bb0;
  margin-bottom: 10px;
}

.all-tech__empty {
  padding: 48px;
  text-align: center;
  color: #9fb0ea;
}

.all-tech__retry {
  margin-top: 12px;
  padding: 6px 18px;
  border: 1px solid #6d5bd0;
  border-radius: 999px;
  background: transparent;
  color: #9d8fee;
  cursor: pointer;
}

.all-tech__retry:hover {
  background: rgba(109, 91, 208, 0.2);
}

.tech-rows {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.tech-row {
  display: flex;
  align-items: center;
  gap: 14px;
  background: rgba(255, 255, 255, 0.06);
  border-radius: 12px;
  padding: 12px 16px;
}

.tech-row__name {
  width: 200px;
  flex-shrink: 0;
  color: #ffffff;
  font-weight: 600;
  font-size: 14px;
  cursor: pointer;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tech-row__name:hover {
  color: #9db4ff;
}

.tech-row__dept {
  width: 100px;
  flex-shrink: 0;
  font-size: 13px;
}

.tech-row__tags {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.tech-row__tags .tag-pill {
  padding: 2px 10px;
  font-size: 12px;
}

.tech-row__booth {
  width: 44px;
  flex-shrink: 0;
  text-align: center;
  font-size: 13px;
  font-weight: 600;
  color: #9db4ff;
}

.tech-row__fav {
  border: none;
  background: transparent;
  cursor: pointer;
  padding: 2px;
}

.row-fav-icon {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: #8b93a7;
  stroke-width: 1.8;
}

.row-fav-icon--on {
  fill: #f5a623;
  stroke: #f5a623;
}

.tech-row__detail {
  flex-shrink: 0;
  border: 1px solid rgba(157, 180, 255, 0.5);
  background: transparent;
  color: #9db4ff;
  border-radius: 999px;
  padding: 6px 14px;
  font-size: 13px;
  cursor: pointer;
}

.tech-row__detail:hover {
  background: #9db4ff;
  color: #0e1638;
}
</style>
