<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { fetchBooths, fetchHotTags, fetchTechs, recommend } from '../api'
import TechCard from '../components/TechCard.vue'
import ChatPanel from '../components/ChatPanel.vue'
import BoothMiniMap from '../components/BoothMiniMap.vue'
import { useChat } from '../stores/chat'

const router = useRouter()
const chat = useChat()

const query = ref('')
const searching = ref(false)
const searched = ref(false)
const cards = ref([])
const message = ref('')
const allTechs = ref([])
const hotTags = ref([])
const booths = ref([])
const railError = ref(false)

// 搜索请求序号:连点热门标签/连续搜索时,旧响应不得覆盖新结果
let searchSeq = 0
// 骨架卡最短展示时间的定时器,卸载时清理
let skeletonTimer = null

async function loadRail() {
  railError.value = false
  try {
    const [techs, tags, boothList] = await Promise.all([fetchTechs(), fetchHotTags(), fetchBooths()])
    allTechs.value = techs
    hotTags.value = tags
    booths.value = boothList
  } catch {
    railError.value = true
  }
}

onMounted(loadRail)
onUnmounted(() => {
  if (skeletonTimer) clearTimeout(skeletonTimer)
})

const boothNameById = computed(() =>
  Object.fromEntries(booths.value.map((b) => [b.id, b.name])),
)

// 浏览态(未搜索):展示全部技术,不显示序号与推荐理由
const browseCards = computed(() =>
  allTechs.value.map((tech) => ({
    tech_id: tech.id,
    name: tech.name,
    tags: tech.tags,
    summary: tech.summary,
    booth_id: tech.booth_id,
    booth_name: boothNameById.value[tech.booth_id] || '',
    department: tech.department,
  })),
)

const displayCards = computed(() => (searched.value ? cards.value : browseCards.value))
const panelTitle = computed(() => (searched.value ? '为你推荐以下技术' : '全部技术成果'))

// 迷你地图图钉标记首个推荐结果所在展台
const highlightBoothId = computed(() =>
  searched.value && cards.value.length ? cards.value[0].booth_id : '',
)

async function onSearch() {
  const q = query.value.trim()
  if (!q || searching.value) return
  const seq = ++searchSeq
  searching.value = true
  try {
    // 骨架卡至少展示 600ms 再淡入结果
    const [result] = await Promise.all([
      recommend(q),
      new Promise((resolve) => {
        skeletonTimer = setTimeout(resolve, 600)
      }),
    ])
    if (seq !== searchSeq) return // 已有更新的搜索,丢弃本次旧响应
    cards.value = result.cards
    message.value = result.message || ''
    searched.value = true
  } catch (err) {
    if (seq !== searchSeq) return
    message.value = err.message || '推荐服务暂时不可用,请稍后重试'
    searched.value = true
    cards.value = []
  } finally {
    if (seq === searchSeq) searching.value = false
  }
}

function useTag(tag) {
  query.value = tag
  onSearch()
}

function goDetail(techId) {
  router.push('/tech/' + encodeURIComponent(techId))
}
</script>

<template>
  <div class="home">
    <div class="home__hero-bg" aria-hidden="true"></div>

    <div class="home__content">
      <div class="home__main">
        <section class="hero">
          <img class="hero__chip" src="../assets/img/hero-chip.png" alt="" aria-hidden="true" />
          <div class="hero__text">
            <h1>跨部门创新技术展</h1>
            <h2>AI 智能推荐助手</h2>
            <p>告诉我你感兴趣的技术,<br />为你推荐最合适的展台和技术!</p>
          </div>
        </section>

        <form class="search-bar" @submit.prevent="onSearch">
          <span class="search-bar__spark" aria-hidden="true">✦</span>
          <input
            v-model="query"
            class="search-bar__input"
            type="text"
            placeholder="告诉我你感兴趣的技术,例如:机器人自动化"
          />
          <button type="submit" class="search-bar__btn">智能推荐 →</button>
        </form>

        <section class="results-panel">
          <header class="results-panel__header">
            <span class="results-panel__spark" aria-hidden="true">✦</span>
            <h3>{{ panelTitle }}</h3>
          </header>

          <div v-if="searching" class="skeleton-list">
            <div v-for="i in 3" :key="i" class="skeleton-card">
              <div class="skeleton-card__media" />
              <div class="skeleton-card__lines">
                <div class="skeleton-line skeleton-line--title" />
                <div class="skeleton-line" />
                <div class="skeleton-line skeleton-line--short" />
              </div>
            </div>
          </div>

          <div v-else-if="railError" class="empty-state">
            <p>技术列表加载失败,请稍后重试</p>
            <button class="tag-pill tag-pill--action" @click="loadRail">重新加载</button>
          </div>

          <div v-else-if="searched && cards.length === 0" class="empty-state">
            <p>{{ message }}</p>
            <div class="empty-state__tags">
              <button
                v-for="t in hotTags.slice(0, 6)"
                :key="t.tag"
                class="tag-pill tag-pill--action"
                @click="useTag(t.tag)"
              >{{ t.tag }}</button>
            </div>
          </div>

          <div v-else class="card-list">
            <TechCard
              v-for="card in displayCards"
              :key="card.tech_id"
              :card="card"
              @detail="goDetail"
              @favorite="() => {}"
            />
          </div>
        </section>
      </div>

      <aside class="home__rail">
        <section class="rail-card">
          <h4 class="rail-card__title">📍 展台快速导航</h4>
          <BoothMiniMap :booths="booths" :highlight-id="highlightBoothId" />
          <router-link class="rail-card__link" to="/map">点击查看展台地图 →</router-link>
        </section>

        <section class="rail-card">
          <h4 class="rail-card__title">🔥 热门技术标签</h4>
          <div class="hot-tags">
            <button
              v-for="t in hotTags"
              :key="t.tag"
              class="tag-pill tag-pill--action"
              @click="useTag(t.tag)"
            >{{ t.tag }}</button>
          </div>
        </section>

        <section class="rail-card rail-card--chat">
          <img class="rail-card__mascot" src="../assets/img/mascot.png" alt="" aria-hidden="true" />
          <h4 class="rail-card__title">💬 还有其他问题?</h4>
          <p class="rail-card__chat-tip">欢迎随时向我提问~</p>
          <button class="rail-card__chat-btn" @click="chat.openPanel()">与我对话</button>
        </section>
      </aside>
    </div>

    <ChatPanel />
  </div>
</template>
