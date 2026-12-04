<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { fetchBooths, fetchQuickPrompts, fetchTechs, recommendStream } from '../api'
import { isAbortError } from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import ChatPanel from '../components/ChatPanel.vue'
import DemandInputPanel from '../components/DemandInputPanel.vue'
import KioskHeader from '../components/KioskHeader.vue'
import MatchResultCard from '../components/MatchResultCard.vue'
import QuickExploreDrawer from '../components/QuickExploreDrawer.vue'
import TechDetailDrawer from '../components/TechDetailDrawer.vue'
import { useVirtualKeyboard } from '../composables/useVirtualKeyboard'
import { useChat } from '../stores/chat'
import { applyQuickPrompt, buildMatchPayload, canSubmitMatch, matchModeMeta } from '../utils/matchQuery'
import { ZONE_DEMAND_TAGS } from '../utils/zonePalette'

const DEFAULT_LOADING_SUBTITLE = '融合关键词粗排与大模型语义理解，为您锁定最契合的技术与展台'

const chat = useChat()
const { isKeyboardOpen } = useVirtualKeyboard()

const query = ref('')
const selectedTags = ref([])
const matching = ref(false)
const refining = ref(false)
const loadingSubtitle = ref(DEFAULT_LOADING_SUBTITLE)
const matchPhase = ref(1) // 1: 需求分析, 2: 智能匹配, 3: 推荐结果
const searched = ref(false)
const cards = ref([])
const message = ref('')
const matchMode = ref('')

const allTechs = ref([])
const quickPrompts = ref([])
const booths = ref([])
const loadError = ref(false)

// 抽屉与次级弹层状态(单页大屏闭环,主屏输入与结果不丢失)
const activeDetailTechId = ref('')
const exploreOpen = ref(false)
const exploreTab = ref('all')
const exploreBoothId = ref('')

let searchSeq = 0
let phaseTimer = null
let activeController = null

function abortActiveStream() {
  if (activeController) {
    activeController.abort()
    activeController = null
  }
}

async function loadLibraryData() {
  loadError.value = false
  try {
    const [techs, prompts, boothList] = await Promise.all([
      fetchTechs(),
      fetchQuickPrompts(),
      fetchBooths(),
    ])
    allTechs.value = techs
    quickPrompts.value = prompts
    booths.value = boothList
  } catch {
    loadError.value = true
  }
}

onMounted(loadLibraryData)

onUnmounted(() => {
  abortActiveStream()
  if (phaseTimer) clearTimeout(phaseTimer)
})

const boothNameById = computed(() =>
  Object.fromEntries(booths.value.map((b) => [b.id, b.name])),
)

const isBusy = computed(() => matching.value || refining.value)
const showRefiningBanner = computed(
  () => refining.value && !matching.value && searched.value && cards.value.length > 0,
)

// 初始待机态精选 3 项代表成果(T001-T003),确保展厅开屏饱满不留白
const featuredCards = computed(() =>
  allTechs.value.slice(0, 3).map((tech, index) => ({
    rank: index + 1,
    tech_id: tech.id,
    name: tech.name,
    field: tech.field,
    tags: tech.tags,
    summary: tech.summary,
    booth_id: tech.booth_id,
    booth_name: boothNameById.value[tech.booth_id] || '',
    department: tech.department,
    media_count: Array.isArray(tech.media) ? tech.media.length : 0,
    reason: '',
    match_score: 0,
  })),
)

const displayCards = computed(() => (searched.value ? cards.value : featuredCards.value))

const modeMeta = computed(() => (searched.value && cards.value.length > 0 ? matchModeMeta(matchMode.value) : null))

const hasActiveState = computed(
  () =>
    searched.value ||
    matching.value ||
    refining.value ||
    query.value.trim().length > 0 ||
    selectedTags.value.length > 0,
)

const activeStep = computed(() => {
  if (matching.value) return matchPhase.value
  if (refining.value) return 2
  if (searched.value) return 3
  return 1
})

function toggleTag(tag) {
  const idx = selectedTags.value.indexOf(tag)
  if (idx >= 0) selectedTags.value.splice(idx, 1)
  else if (selectedTags.value.length < 10) selectedTags.value.push(tag)
}

function clearTags() {
  selectedTags.value = []
}

function clearQuery() {
  query.value = ''
}

async function runMatch() {
  if (isBusy.value || !canSubmitMatch(query.value, selectedTags.value)) return
  const payload = buildMatchPayload(query.value, selectedTags.value)
  abortActiveStream()
  const controller = new AbortController()
  activeController = controller
  const seq = ++searchSeq
  matching.value = true
  refining.value = false
  loadingSubtitle.value = DEFAULT_LOADING_SUBTITLE
  matchPhase.value = 1
  if (phaseTimer) clearTimeout(phaseTimer)
  phaseTimer = setTimeout(() => {
    if (seq === searchSeq && matching.value) matchPhase.value = 2
  }, 240)

  try {
    await recommendStream(payload.query, payload.tags, {
      signal: controller.signal,
      onCoarse(data) {
        if (seq !== searchSeq) return
        if (phaseTimer) {
          clearTimeout(phaseTimer)
          phaseTimer = null
        }
        if (Array.isArray(data.cards) && data.cards.length > 0) {
          cards.value = data.cards
          searched.value = true
          matching.value = false
          refining.value = true
          matchMode.value = 'refining'
          message.value = ''
          matchPhase.value = 2
        } else if (data.refining) {
          matching.value = true
          refining.value = true
          matchPhase.value = 2
          loadingSubtitle.value = '字面粗排未命中，正在调用大模型全库语义匹配…'
        }
      },
      onFinal(result) {
        if (seq !== searchSeq) return
        if (phaseTimer) {
          clearTimeout(phaseTimer)
          phaseTimer = null
        }
        cards.value = result.cards || []
        message.value = result.message || ''
        matchMode.value = result.match_mode || ''
        searched.value = true
        matching.value = false
        refining.value = false
        matchPhase.value = 3
      },
    })
  } catch (err) {
    if (seq !== searchSeq || isAbortError(err) || controller.signal.aborted) return
    if (refining.value && searched.value && cards.value.length > 0) {
      // 粗排卡片已展示时若流意外中断,保留粗排结果并提示降级,不清空页面
      matchMode.value = 'coarse_fallback'
      message.value = 'AI 深度匹配暂未完成，当前展示关键词粗排结果'
      matchPhase.value = 3
    } else {
      cards.value = []
      message.value = err.message || '推荐服务暂时不可用，请稍后重试'
      matchMode.value = 'none'
      searched.value = true
      matchPhase.value = 3
    }
  } finally {
    if (activeController === controller) activeController = null
    if (seq === searchSeq) {
      matching.value = false
      refining.value = false
    }
  }
}

function onQuickPrompt(text) {
  if (isBusy.value) return
  const next = applyQuickPrompt(text)
  query.value = next.query
  selectedTags.value = next.selectedTags
  runMatch()
}

function pickTagAndMatch(tag) {
  if (isBusy.value) return
  if (!selectedTags.value.includes(tag)) {
    selectedTags.value = [tag]
  }
  query.value = ''
  runMatch()
}

function resetKiosk() {
  abortActiveStream()
  searchSeq += 1
  if (phaseTimer) clearTimeout(phaseTimer)
  query.value = ''
  selectedTags.value = []
  searched.value = false
  matching.value = false
  refining.value = false
  loadingSubtitle.value = DEFAULT_LOADING_SUBTITLE
  matchPhase.value = 1
  cards.value = []
  message.value = ''
  matchMode.value = ''
  activeDetailTechId.value = ''
  exploreOpen.value = false
  chat.closePanel()
  chat.resetConversation()
}

function openDetail(techId) {
  activeDetailTechId.value = techId
}

function openExplore(tab = 'all', boothId = '') {
  exploreTab.value = tab
  exploreBoothId.value =
    boothId || (searched.value && cards.value.length ? cards.value[0].booth_id : '')
  exploreOpen.value = true
}

function openMapForBooth(boothId) {
  activeDetailTechId.value = ''
  openExplore('map', boothId)
}

function openTechFromExplore(techId) {
  exploreOpen.value = false
  activeDetailTechId.value = techId
}
</script>

<template>
  <div :class="['kiosk-home', { 'kiosk-home--keyboard': isKeyboardOpen }]">
    <KioskHeader
      :show-reset="hasActiveState"
      :compact="isKeyboardOpen"
      @open-explore="openExplore"
      @reset="resetKiosk"
    />

    <main class="kiosk-stage">
      <!-- 左栏：需求输入工作区 -->
      <div class="kiosk-stage__left">
        <DemandInputPanel
          :query="query"
          :selected-tags="selectedTags"
          :zone-tags="ZONE_DEMAND_TAGS"
          :quick-prompts="quickPrompts"
          :matching="matching"
          :refining="refining"
          :keyboard-open="isKeyboardOpen"
          @update:query="query = $event"
          @toggle-tag="toggleTag"
          @clear-tags="clearTags"
          @clear-query="clearQuery"
          @quick-prompt="onQuickPrompt"
          @submit="runMatch"
        />
      </div>

      <!-- 右栏：智能匹配与推荐结果展示区 -->
      <section class="kiosk-stage__right kiosk-glass" aria-label="智能推荐结果区">
        <!-- 顶部三步流程条 -->
        <ol class="stepper" aria-label="智能匹配流程">
          <li :class="['stepper__item', { 'stepper__item--done': activeStep >= 1, 'stepper__item--active': activeStep === 1 }]">
            <span class="stepper__dot"><AppIcon name="check" :size="13" /></span>
            <span>需求分析</span>
          </li>
          <li :class="['stepper__line', { 'stepper__line--lit': activeStep >= 2 }]" aria-hidden="true" />
          <li
            :class="[
              'stepper__item',
              {
                'stepper__item--done': activeStep >= 2,
                'stepper__item--active': activeStep === 2,
                'stepper__item--refining': refining && !matching,
              },
            ]"
          >
            <span class="stepper__dot"><AppIcon name="check" :size="13" /></span>
            <span>智能匹配</span>
          </li>
          <li
            :class="[
              'stepper__line',
              {
                'stepper__line--lit': activeStep >= 3,
                'stepper__line--flowing': refining && !matching,
              },
            ]"
            aria-hidden="true"
          />
          <li :class="['stepper__item', { 'stepper__item--done': activeStep >= 3, 'stepper__item--active': activeStep === 3 }]">
            <span class="stepper__dot"><AppIcon name="check" :size="13" /></span>
            <span>推荐结果</span>
          </li>
        </ol>

        <!-- 结果主标题区 -->
        <header class="results-head">
          <div :class="['results-head__check', { 'results-head__check--spin': matching || refining }]" aria-hidden="true">
            <AppIcon :name="matching || refining ? 'spark' : 'check'" :size="24" />
          </div>
          <div class="results-head__text">
            <h2 v-if="matching">正在分析需求并智能匹配成果库…</h2>
            <h2 v-else-if="showRefiningBanner">
              AI 正在深度匹配中，已先展示 <span class="results-head__num">{{ cards.length }}</span> 项初步结果
            </h2>
            <h2 v-else-if="searched && cards.length > 0">
              为你找到 <span class="results-head__num">{{ cards.length }}</span> 个最佳合作推荐
            </h2>
            <h2 v-else-if="searched && cards.length === 0">暂未找到完全匹配的技术成果</h2>
            <h2 v-else-if="!allTechs.length">成果库暂未导入技术成果</h2>
            <h2 v-else>
              精选 <span class="results-head__num">{{ featuredCards.length }}</span> 个热门创新成果
            </h2>

            <p v-if="matching">{{ loadingSubtitle || DEFAULT_LOADING_SUBTITLE }}</p>
            <p v-else-if="showRefiningBanner" class="results-head__refining-tip">
              以下为关键词快速粗排预览，大模型精排完成后将自动刷新排序、匹配度与推荐理由
            </p>
            <div v-else-if="searched && cards.length > 0" class="results-head__subrow">
              <span
                v-if="modeMeta"
                :class="['match-mode-badge', `match-mode-badge--${modeMeta.tone}`]"
                data-testid="match-mode-badge"
              >
                <AppIcon :name="modeMeta.icon" :size="13" />
                <span>{{ modeMeta.label }}</span>
              </span>
              <p :class="{ 'results-head__notice': Boolean(message) }">
                {{ message || modeMeta?.desc || '基于技术能力、业务场景与多维需求标签的智能匹配' }}
              </p>
            </div>
            <p v-else-if="searched && cards.length === 0">
              {{ message || '可以换个说法描述，或点选下方展区标签直接探索' }}
            </p>
            <p v-else-if="!allTechs.length">请先前往管理后台导入真实技术成果，导入后即可开启智能撮合</p>
            <p v-else>在左侧手写描述需求、点击快捷提问词或勾选展区标签，AI 即刻为您精准撮合</p>
          </div>
        </header>

        <!-- 粗排阶段显性 AI 深度匹配进度横幅 -->
        <div
          v-if="showRefiningBanner"
          class="refining-banner"
          role="status"
          aria-live="polite"
          data-testid="refining-banner"
        >
          <div class="refining-banner__row">
            <span class="refining-banner__spinner" aria-hidden="true" />
            <span
              class="match-mode-badge match-mode-badge--refining"
              data-testid="match-mode-badge"
            >
              <AppIcon name="spark" :size="13" />
              <span>{{ modeMeta?.label || 'AI 深度匹配中' }}</span>
            </span>
            <span class="refining-banner__text">
              {{ modeMeta?.desc || '大模型正在深度语义分析与精排，完成后将自动刷新排序与推荐理由…' }}
            </span>
          </div>
          <div class="refining-banner__track" aria-hidden="true">
            <div class="refining-banner__bar" />
          </div>
        </div>

        <!-- 核心推荐卡片区(1080p 一屏承载 3 张卡免滚动，紧凑视口自动纵向滚动防遮挡) -->
        <div class="results-body kiosk-scroll">
          <div v-if="matching" class="kiosk-skeletons" aria-label="正在加载推荐结果">
            <div v-for="i in 3" :key="i" class="kiosk-skeleton">
              <div class="kiosk-skeleton__icon" />
              <div class="kiosk-skeleton__lines">
                <div class="kiosk-skeleton__line kiosk-skeleton__line--lg" />
                <div class="kiosk-skeleton__line" />
                <div class="kiosk-skeleton__line kiosk-skeleton__line--sm" />
              </div>
              <div class="kiosk-skeleton__ring" />
            </div>
          </div>

          <div v-else-if="loadError" class="results-empty">
            <p>成果库加载失败，请检查网络连接后重试</p>
            <button type="button" class="results-empty__btn" @click="loadLibraryData">重新加载</button>
          </div>

          <div v-else-if="searched && cards.length === 0" class="results-empty">
            <p>试试以下展区方向，一键发现对应展台与专家：</p>
            <div class="results-empty__tags">
              <button
                v-for="tag in ZONE_DEMAND_TAGS"
                :key="tag.label"
                type="button"
                class="results-empty__tag"
                :disabled="isBusy"
                @click="pickTagAndMatch(tag.label)"
              >
                {{ tag.label }}
              </button>
            </div>
          </div>

          <div v-else-if="!searched && allTechs.length === 0" class="results-empty">
            <p>当前成果库为空，暂无可展示的技术成果。</p>
          </div>

          <div v-else class="match-cards-stack">
            <MatchResultCard
              v-for="card in displayCards"
              :key="card.tech_id"
              :card="card"
              :is-best="searched && !refining && card.rank === 1"
              :is-matched="searched"
              :refining="refining"
              @detail="openDetail"
            />
          </div>
        </div>

        <!-- 底部快捷扩展药丸栏(对应参考图底部操作条) -->
        <footer class="results-dock">
          <span class="results-dock__lead">
            <AppIcon name="spark" :size="15" class="results-dock__lead-icon" />
            <span>还可以：</span>
          </span>
          <button
            type="button"
            class="results-dock__action"
            data-testid="dock-all-btn"
            @click="openExplore('all')"
          >
            <span>浏览全部技术成果</span>
            <AppIcon name="chevron-right" :size="15" />
          </button>
          <span class="results-dock__sep" aria-hidden="true">|</span>
          <button
            type="button"
            class="results-dock__action"
            data-testid="dock-map-btn"
            @click="openExplore('map')"
          >
            <span>展馆展台导航</span>
            <AppIcon name="chevron-right" :size="15" />
          </button>
          <span class="results-dock__sep" aria-hidden="true">|</span>
          <button
            type="button"
            class="results-dock__action"
            data-testid="dock-chat-btn"
            @click="chat.openPanel()"
          >
            <span>向 AI 导览追问</span>
            <AppIcon name="chevron-right" :size="15" />
          </button>
        </footer>
      </section>
    </main>

    <!-- 详情抽屉(点击卡片打开,不跳离主屏) -->
    <TechDetailDrawer
      :tech-id="activeDetailTechId"
      @close="activeDetailTechId = ''"
      @open-map="openMapForBooth"
    />

    <!-- 展馆速览抽屉(弱化的全部技术 + 展台平面图按需打开) -->
    <QuickExploreDrawer
      :open="exploreOpen"
      :initial-tab="exploreTab"
      :initial-booth-id="exploreBoothId"
      :techs="allTechs"
      :booths="booths"
      @close="exploreOpen = false"
      @select-tech="openTechFromExplore"
    />

    <!-- 深色 AI 导览对话浮窗 -->
    <ChatPanel />
  </div>
</template>

<style scoped>
.kiosk-home {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  height: 100dvh;
  max-height: 100dvh;
  overflow: hidden;
}

.kiosk-stage {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(380px, 40%) minmax(0, 60%);
  gap: clamp(16px, 1.8vw, 28px);
  padding: 6px clamp(18px, 2.4vw, 38px) clamp(14px, 2vh, 26px);
  max-width: 1920px;
  width: 100%;
  margin: 0 auto;
}

.kiosk-stage__left,
.kiosk-stage__right {
  min-height: 0;
}

.kiosk-stage__right {
  display: flex;
  flex-direction: column;
  padding: clamp(14px, 1.8vh, 22px) clamp(18px, 1.8vw, 28px) clamp(12px, 1.5vh, 18px);
  gap: clamp(10px, 1.3vh, 16px);
  overflow: hidden;
}

/* 三步流程进度条 */
.stepper {
  list-style: none;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  flex-shrink: 0;
}

.stepper__item {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 14.5px;
  font-weight: 600;
  color: rgba(148, 179, 228, 0.56);
  transition: color 0.25s;
}

.stepper__dot {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  border: 1.5px solid rgba(148, 179, 228, 0.35);
  background: rgba(15, 34, 78, 0.72);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: rgba(148, 179, 228, 0.5);
  transition: all 0.25s;
}

.stepper__item--done {
  color: #cfe6ff;
}

.stepper__item--done .stepper__dot {
  border-color: var(--kiosk-sky);
  background: rgba(56, 189, 248, 0.24);
  color: var(--kiosk-cyan);
}

.stepper__item--active {
  color: #ffffff;
}

.stepper__item--active .stepper__dot {
  border-color: #a5f3fc;
  background: linear-gradient(135deg, #06b6d4 0%, #3b82f6 100%);
  color: #ffffff;
  box-shadow: 0 0 16px rgba(34, 211, 238, 0.72);
}

.stepper__item--refining .stepper__dot {
  animation: pulseGlow 1.5s ease-in-out infinite;
}

.stepper__line {
  width: clamp(44px, 5vw, 96px);
  height: 2px;
  border-radius: 999px;
  background: rgba(96, 165, 250, 0.22);
  transition: background 0.3s, box-shadow 0.3s;
}

.stepper__line--lit {
  background: linear-gradient(90deg, #38bdf8 0%, #22d3ee 100%);
  box-shadow: 0 0 10px rgba(34, 211, 238, 0.55);
}

.stepper__line--flowing {
  background: linear-gradient(90deg, rgba(56, 189, 248, 0.25) 0%, #22d3ee 48%, #a855f7 68%, rgba(96, 165, 250, 0.22) 100%);
  background-size: 220% 100%;
  animation: refiningFlow 1.4s linear infinite;
}

/* 结果主标题区 */
.results-head {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 14px;
  flex-shrink: 0;
  padding: 2px 0;
}

.results-head__check {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #67e8f9;
  background: radial-gradient(circle, rgba(34, 211, 238, 0.26) 0%, rgba(14, 165, 233, 0.08) 72%);
  border: 2px solid rgba(34, 211, 238, 0.65);
  box-shadow: 0 0 24px rgba(34, 211, 238, 0.4);
  flex-shrink: 0;
}

.results-head__check--spin {
  animation: pulseGlow 1.3s ease-in-out infinite;
}

@keyframes pulseGlow {
  0%, 100% { transform: scale(1); box-shadow: 0 0 18px rgba(34, 211, 238, 0.38); }
  50% { transform: scale(1.07); box-shadow: 0 0 32px rgba(56, 189, 248, 0.78); }
}

.results-head__text h2 {
  font-size: clamp(20px, 1.65vw, 27px);
  font-weight: 800;
  color: #ffffff;
  letter-spacing: 0.8px;
  line-height: 1.25;
}

.results-head__num {
  color: var(--kiosk-gold);
  font-size: 1.2em;
  margin: 0 2px;
  text-shadow: 0 0 16px rgba(251, 191, 36, 0.45);
}

.results-head__text p {
  margin-top: 3px;
  font-size: 13.5px;
  color: var(--kiosk-text-3);
}

.results-head__notice {
  color: var(--kiosk-gold) !important;
}

.results-head__refining-tip {
  color: #a5f3fc !important;
}

.results-head__subrow {
  margin-top: 4px;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 10px;
}

.results-head__subrow p {
  margin-top: 0;
}

/* 粗排阶段 AI 深度匹配显性横幅 */
.refining-banner {
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 16px;
  border-radius: 14px;
  background: linear-gradient(95deg, rgba(14, 165, 233, 0.22) 0%, rgba(59, 130, 246, 0.24) 48%, rgba(124, 58, 237, 0.26) 100%);
  border: 1.5px solid rgba(56, 189, 248, 0.62);
  box-shadow: 0 0 24px rgba(34, 211, 238, 0.2), inset 0 1px 0 rgba(165, 243, 252, 0.28);
}

.refining-banner__row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 10px;
}

.refining-banner__spinner {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 2.5px solid rgba(165, 243, 252, 0.28);
  border-top-color: #22d3ee;
  border-right-color: #a855f7;
  animation: refiningSpin 0.85s linear infinite;
  flex-shrink: 0;
}

.refining-banner__text {
  font-size: 13.5px;
  font-weight: 600;
  color: #e0f2fe;
  line-height: 1.4;
}

.refining-banner__track {
  position: relative;
  width: 100%;
  height: 4px;
  border-radius: 999px;
  background: rgba(15, 34, 78, 0.72);
  overflow: hidden;
}

.refining-banner__bar {
  position: absolute;
  inset: 0 auto 0 0;
  width: 42%;
  border-radius: 999px;
  background: linear-gradient(90deg, #06b6d4 0%, #38bdf8 50%, #a855f7 100%);
  box-shadow: 0 0 12px rgba(34, 211, 238, 0.75);
  animation: refiningSlide 1.4s ease-in-out infinite;
}

@keyframes refiningSpin {
  to { transform: rotate(360deg); }
}

@keyframes refiningSlide {
  0% { transform: translateX(-110%); }
  100% { transform: translateX(260%); }
}

@keyframes refiningFlow {
  0% { background-position: 200% 0; }
  100% { background-position: -20% 0; }
}

.match-mode-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 11px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 700;
  letter-spacing: 0.3px;
  white-space: nowrap;
}

.match-mode-badge--refining {
  color: #a5f3fc;
  background: linear-gradient(95deg, rgba(14, 165, 233, 0.24) 0%, rgba(99, 102, 241, 0.34) 100%);
  border: 1px solid rgba(56, 189, 248, 0.62);
  box-shadow: 0 0 14px rgba(56, 189, 248, 0.28);
  animation: refiningPulse 1.6s ease-in-out infinite;
}

@keyframes refiningPulse {
  0%, 100% {
    opacity: 1;
    box-shadow: 0 0 10px rgba(56, 189, 248, 0.24);
  }
  50% {
    opacity: 0.78;
    box-shadow: 0 0 20px rgba(99, 102, 241, 0.48);
  }
}

.match-mode-badge--llm {
  color: #67e8f9;
  background: linear-gradient(95deg, rgba(6, 182, 212, 0.24) 0%, rgba(124, 58, 237, 0.32) 100%);
  border: 1px solid rgba(34, 211, 238, 0.58);
  box-shadow: 0 0 14px rgba(34, 211, 238, 0.24);
}

.match-mode-badge--coarse {
  color: #93c5fd;
  background: rgba(30, 58, 138, 0.42);
  border: 1px dashed rgba(96, 165, 250, 0.52);
}

.match-mode-badge--fallback {
  color: #fcd34d;
  background: rgba(180, 83, 9, 0.26);
  border: 1px solid rgba(251, 191, 36, 0.56);
}

/* 推荐卡片容器:1080p 一屏舒展，紧凑视口保留完整卡片高度并平滑滚动，杜绝标题被遮挡 */
.results-body {
  flex: 1;
  min-height: 0;
  min-width: 0;
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 4px 2px;
}

.match-cards-stack {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: repeat(3, minmax(min-content, 1fr));
  gap: clamp(10px, 1.35vh, 16px);
  flex: 1 0 auto;
  min-height: 0;
  min-width: 0;
}

/* 深色科技骨架屏 */
.kiosk-skeletons {
  display: grid;
  grid-template-rows: repeat(3, minmax(0, 1fr));
  gap: clamp(10px, 1.35vh, 16px);
  height: 100%;
}

.kiosk-skeleton {
  display: flex;
  align-items: center;
  gap: 20px;
  padding: 18px 22px;
  border-radius: 20px;
  background: rgba(13, 30, 68, 0.65);
  border: 1px solid rgba(56, 189, 248, 0.22);
}

.kiosk-skeleton__icon {
  width: 66px;
  height: 66px;
  border-radius: 18px;
  flex-shrink: 0;
  background: linear-gradient(90deg, rgba(30, 58, 128, 0.5) 25%, rgba(56, 189, 248, 0.26) 50%, rgba(30, 58, 128, 0.5) 75%);
  background-size: 200% 100%;
  animation: kioskShimmer 1.2s infinite;
}

.kiosk-skeleton__lines {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.kiosk-skeleton__line {
  height: 14px;
  border-radius: 8px;
  background: linear-gradient(90deg, rgba(30, 58, 128, 0.5) 25%, rgba(56, 189, 248, 0.26) 50%, rgba(30, 58, 128, 0.5) 75%);
  background-size: 200% 100%;
  animation: kioskShimmer 1.2s infinite;
}

.kiosk-skeleton__line--lg {
  width: 48%;
  height: 20px;
}

.kiosk-skeleton__line--sm {
  width: 68%;
}

.kiosk-skeleton__ring {
  width: 72px;
  height: 72px;
  border-radius: 50%;
  flex-shrink: 0;
  background: linear-gradient(90deg, rgba(30, 58, 128, 0.5) 25%, rgba(56, 189, 248, 0.26) 50%, rgba(30, 58, 128, 0.5) 75%);
  background-size: 200% 100%;
  animation: kioskShimmer 1.2s infinite;
}

@keyframes kioskShimmer {
  from { background-position: 200% 0; }
  to { background-position: -200% 0; }
}

.results-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 18px;
  padding: 36px 24px;
  text-align: center;
  color: var(--kiosk-text-2);
  font-size: 16px;
}

.results-empty__btn {
  min-height: 48px;
  padding: 0 28px;
  border: none;
  border-radius: 999px;
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  font-size: 15px;
  font-weight: 700;
  cursor: pointer;
}

.results-empty__tags {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 12px;
}

.results-empty__tag {
  min-height: 46px;
  padding: 0 20px;
  border-radius: 999px;
  border: 1.5px solid rgba(56, 189, 248, 0.42);
  background: rgba(18, 42, 94, 0.78);
  color: #eaf4ff;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s, border-color 0.2s;
}

.results-empty__tag:hover {
  border-color: var(--kiosk-cyan);
  background: var(--kiosk-grad-cta);
}

/* 底部扩展操作药丸条 */
.results-dock {
  flex-shrink: 0;
  align-self: center;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 6px 12px;
  padding: 6px 22px;
  min-height: 48px;
  border-radius: 999px;
  background: rgba(11, 26, 62, 0.86);
  border: 1px solid rgba(56, 189, 248, 0.3);
  box-shadow: 0 8px 24px rgba(2, 6, 23, 0.45);
}

.results-dock__lead {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  color: var(--kiosk-text-3);
}

.results-dock__lead-icon {
  color: var(--kiosk-sky);
}

.results-dock__action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 38px;
  padding: 0 10px;
  border: none;
  border-radius: 999px;
  background: transparent;
  color: #e6f3ff;
  font-size: 14.5px;
  font-weight: 600;
  cursor: pointer;
  transition: color 0.18s, background 0.18s;
}

.results-dock__action:hover {
  color: var(--kiosk-cyan);
  background: rgba(56, 189, 248, 0.12);
}

.results-dock__sep {
  color: rgba(96, 165, 250, 0.35);
}

/* 软键盘/手写板弹起防遮挡：自动聚焦左栏输入区,允许小视口滚动不裁切按钮 */
.kiosk-home--keyboard {
  height: auto;
  max-height: none;
  min-height: 100dvh;
  overflow-y: auto;
}

.kiosk-home--keyboard .kiosk-stage {
  padding-bottom: 12px;
}

/* 非 16:9 窄屏或低高度窗口优雅降级,开发测试与多终端均不截断 */
@media (max-width: 1120px), (max-height: 700px) {
  .kiosk-home {
    height: auto;
    max-height: none;
    min-height: 100dvh;
    overflow-y: auto;
  }

  .kiosk-stage {
    grid-template-columns: 1fr;
  }

  .match-cards-stack {
    grid-template-rows: none;
    display: flex;
    flex-direction: column;
  }
}
</style>
