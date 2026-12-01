<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import { fetchTech } from '../api'
import { useChat } from '../stores/chat'
import { domainVisual } from '../utils/matchQuery'
import { formatZoneLabel } from '../utils/zonePalette'
import AppIcon from './AppIcon.vue'
import TechMediaGallery from './TechMediaGallery.vue'

const props = defineProps({
  techId: { type: String, default: '' },
})

const emit = defineEmits(['close', 'open-map'])

const chat = useChat()

const detail = ref(null)
const loading = ref(false)
const notFound = ref(false)
const loadFailed = ref(false)

let loadSeq = 0

async function load(id) {
  if (!id) {
    detail.value = null
    return
  }
  const seq = ++loadSeq
  loading.value = true
  notFound.value = false
  loadFailed.value = false
  try {
    const result = await fetchTech(id)
    if (seq !== loadSeq) return
    detail.value = result
  } catch (err) {
    if (seq !== loadSeq) return
    detail.value = null
    notFound.value = err.status === 404
    loadFailed.value = !notFound.value
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}

watch(() => props.techId, load, { immediate: true })

function onKeydown(event) {
  if (event.key === 'Escape' && props.techId) {
    emit('close')
  }
}

watch(
  () => Boolean(props.techId),
  (open) => {
    if (typeof window === 'undefined') return
    if (open) window.addEventListener('keydown', onKeydown)
    else window.removeEventListener('keydown', onKeydown)
  },
  { immediate: true },
)

onUnmounted(() => {
  if (typeof window !== 'undefined') window.removeEventListener('keydown', onKeydown)
})

const tech = computed(() => detail.value?.tech || null)
const booth = computed(() => detail.value?.booth || null)
const experts = computed(() => detail.value?.experts || [])
const questions = computed(() => detail.value?.suggested_questions || [])
const visual = computed(() =>
  tech.value ? domainVisual(tech.value.field, tech.value.tags, tech.value.department) : null,
)
const hasHighlights = computed(() =>
  Boolean(tech.value?.core_tech || tech.value?.advantages || tech.value?.scenarios),
)
const hasPromotion = computed(() =>
  Boolean(tech.value?.recommend_reason || tech.value?.promotion),
)
const hasCooperation = computed(() =>
  Boolean(tech.value?.cooperation_mode || tech.value?.tech_demands),
)

function askQuestion(question) {
  if (!tech.value) return
  chat.openPanel({ id: tech.value.id, name: tech.value.name })
  chat.send(question)
}

function openChatPanel() {
  if (!tech.value) return
  chat.openPanel({ id: tech.value.id, name: tech.value.name })
}
</script>

<template>
  <transition name="drawer-fade">
    <div
      v-if="techId"
      class="detail-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="技术成果详情"
      data-testid="tech-detail-drawer"
      @click.self="emit('close')"
    >
      <div class="detail-drawer kiosk-glass">
        <header class="detail-drawer__bar">
          <button
            type="button"
            class="kiosk-back-btn"
            data-testid="drawer-close-back"
            @click="emit('close')"
          >
            <AppIcon name="chevron-left" :size="18" />
            <span>返回匹配结果</span>
          </button>

          <div v-if="tech" class="detail-drawer__meta-pill">
            <span>成果编号 <strong>{{ tech.id }}</strong></span>
            <span>·</span>
            <span>{{ tech.department }}</span>
          </div>

          <button
            type="button"
            class="detail-drawer__close"
            aria-label="关闭详情"
            data-testid="drawer-close-x"
            @click="emit('close')"
          >
            <AppIcon name="close" :size="22" />
          </button>
        </header>

        <div class="detail-drawer__scroll kiosk-scroll">
          <div v-if="loading" class="detail-state">正在加载技术成果详情…</div>
          <div v-else-if="notFound" class="detail-state">未找到该技术成果，可能已被移除。</div>
          <div v-else-if="loadFailed" class="detail-state">
            <p>详情加载失败，请稍后重试。</p>
            <button type="button" class="detail-state__retry" @click="load(techId)">重新加载</button>
          </div>

          <template v-else-if="tech">
            <!-- 顶部概览 + 醒目展台定位卡 -->
            <section class="detail-hero">
              <div class="detail-hero__left">
                <div
                  v-if="visual"
                  class="detail-hero__icon"
                  :style="{ background: visual.gradient, boxShadow: `0 10px 26px ${visual.glow}` }"
                >
                  <AppIcon :name="visual.icon" :size="36" />
                </div>
                <div class="detail-hero__text">
                  <div class="detail-hero__pills">
                    <span class="detail-pill detail-pill--cyan">{{ tech.field }}</span>
                    <span class="detail-pill detail-pill--blue">{{ tech.department }}</span>
                    <span v-if="tech.contributor" class="detail-pill detail-pill--subtle">
                      第一贡献人：{{ tech.contributor }}
                    </span>
                  </div>
                  <h2>{{ tech.name }}</h2>
                  <p class="detail-hero__summary">{{ tech.summary }}</p>
                  <div class="detail-hero__tags">
                    <span v-for="tag in tech.tags" :key="tag" class="kiosk-tag">{{ tag }}</span>
                  </div>
                </div>
              </div>

              <div v-if="booth" class="detail-booth-card">
                <div class="detail-booth-card__top">
                  <span class="detail-booth-card__no">{{ booth.id }}</span>
                  <span class="detail-booth-card__zone">{{ formatZoneLabel(booth.zone, booth.sub_zone) }}</span>
                </div>
                <div class="detail-booth-card__name">{{ booth.name }}</div>
                <div class="detail-booth-card__loc">位置：{{ booth.location }}</div>
                <p v-if="booth.intro" class="detail-booth-card__intro">{{ booth.intro }}</p>
                <button
                  type="button"
                  class="detail-booth-card__btn"
                  data-testid="drawer-open-map"
                  @click="emit('open-map', booth.id)"
                >
                  <AppIcon name="map" :size="17" />
                  <span>查看展台平面图</span>
                </button>
              </div>
            </section>

            <!-- 双栏主体：左侧详述、右侧专家 + 零打字 AI 追问 -->
            <div class="detail-grid">
              <div class="detail-main">
                <section v-if="tech.problems" class="info-card">
                  <h3>
                    <span class="icon-badge"><AppIcon name="help" :size="16" /></span>
                    解决什么问题
                  </h3>
                  <p>{{ tech.problems }}</p>
                </section>

                <section v-if="hasHighlights" class="info-card">
                  <h3>
                    <span class="icon-badge icon-badge--violet"><AppIcon name="bulb" :size="16" /></span>
                    核心优势与应用场景
                  </h3>
                  <div class="kv-stack">
                    <p v-if="tech.core_tech" class="kv-item"><strong>核心技术：</strong>{{ tech.core_tech }}</p>
                    <p v-if="tech.advantages" class="kv-item"><strong>技术优势：</strong>{{ tech.advantages }}</p>
                    <p v-if="tech.scenarios" class="kv-item"><strong>应用场景：</strong>{{ tech.scenarios }}</p>
                  </div>
                </section>

                <section v-if="tech.cases" class="info-card">
                  <h3>
                    <span class="icon-badge icon-badge--amber"><AppIcon name="trophy" :size="16" /></span>
                    落地案例
                  </h3>
                  <p>{{ tech.cases }}</p>
                </section>

                <TechMediaGallery :media="tech.media || []" />

                <section v-if="hasPromotion" class="info-card">
                  <h3>
                    <span class="icon-badge icon-badge--violet"><AppIcon name="spark" :size="16" /></span>
                    推荐亮点与复制推广
                  </h3>
                  <div class="kv-stack">
                    <p v-if="tech.recommend_reason" class="kv-item">
                      <strong>推荐理由：</strong>{{ tech.recommend_reason }}
                    </p>
                    <p v-if="tech.promotion" class="kv-item">
                      <strong>复制/推广情况：</strong>{{ tech.promotion }}
                    </p>
                  </div>
                </section>

                <section v-if="hasCooperation" class="info-card">
                  <h3>
                    <span class="icon-badge"><AppIcon name="dept" :size="16" /></span>
                    合作方式与技术诉求
                  </h3>
                  <div class="kv-stack">
                    <p v-if="tech.cooperation_mode" class="kv-item">
                      <strong>合作方式：</strong>{{ tech.cooperation_mode }}
                    </p>
                    <p v-if="tech.tech_demands" class="kv-item">
                      <strong>技术方向诉求：</strong>{{ tech.tech_demands }}
                    </p>
                  </div>
                </section>
              </div>

              <aside class="detail-side">
                <section v-if="experts.length" class="info-card">
                  <h3>
                    <span class="icon-badge"><AppIcon name="dept" :size="16" /></span>
                    去展台找谁交流（{{ experts.length }} 位专家）
                  </h3>
                  <ul class="expert-cards">
                    <li v-for="expert in experts" :key="expert.id" class="expert-card">
                      <span class="expert-card__avatar" aria-hidden="true">{{ expert.name.slice(0, 1) }}</span>
                      <div class="expert-card__info">
                        <div class="expert-card__head">
                          <strong>{{ expert.name }}</strong>
                          <span>{{ expert.title }}</span>
                        </div>
                        <p class="expert-card__meta">方向：{{ expert.specialty }}</p>
                        <p class="expert-card__meta">
                          <span>{{ expert.schedule }}</span>
                          <span v-if="expert.contact">· {{ expert.contact }}</span>
                        </p>
                      </div>
                    </li>
                  </ul>
                </section>

                <section class="info-card info-card--ai">
                  <h3>
                    <span class="icon-badge icon-badge--violet"><AppIcon name="chat" :size="16" /></span>
                    一键向 AI 导览追问
                  </h3>
                  <p class="ai-tip">轻点任意建议问题，无需打字即刻获取解答：</p>
                  <div class="suggest-list">
                    <button
                      v-for="(q, i) in questions"
                      :key="i"
                      type="button"
                      class="suggest-btn"
                      @click="askQuestion(q)"
                    >
                      <span class="suggest-btn__num">{{ i + 1 }}</span>
                      <span>{{ q }}</span>
                    </button>
                  </div>
                  <button type="button" class="ai-open-btn" @click="openChatPanel">
                    <AppIcon name="spark" :size="18" />
                    <span>打开 AI 连续对话</span>
                  </button>
                </section>
              </aside>
            </div>
          </template>
        </div>
      </div>
    </div>
  </transition>
</template>

<style scoped>
.detail-backdrop {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: flex;
  justify-content: flex-end;
  background: rgba(2, 6, 20, 0.72);
  backdrop-filter: blur(8px);
}

.detail-drawer {
  width: min(1200px, 94vw);
  height: 100dvh;
  border-radius: 26px 0 0 26px;
  border-right: none;
  background: linear-gradient(180deg, rgba(8, 20, 50, 0.96) 0%, rgba(5, 13, 34, 0.98) 100%);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.detail-drawer__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 26px;
  border-bottom: 1px solid rgba(56, 189, 248, 0.18);
  background: rgba(6, 16, 42, 0.75);
  flex-shrink: 0;
}

.detail-drawer__meta-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 16px;
  border-radius: 999px;
  background: rgba(20, 44, 96, 0.65);
  border: 1px solid rgba(96, 165, 250, 0.24);
  font-size: 14px;
  color: var(--kiosk-text-2);
}

.detail-drawer__meta-pill strong {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  color: var(--kiosk-cyan);
}

.detail-drawer__close {
  width: 50px;
  height: 50px;
  border-radius: 50%;
  border: 1px solid rgba(56, 189, 248, 0.36);
  background: rgba(18, 40, 88, 0.8);
  color: #e6f2ff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: border-color 0.2s, background 0.2s, transform 0.15s;
}

.detail-drawer__close:hover {
  border-color: var(--kiosk-cyan);
  background: rgba(34, 211, 238, 0.22);
}

.detail-drawer__close:active {
  transform: scale(0.94);
}

.detail-drawer__scroll {
  flex: 1;
  overflow-y: auto;
  padding: 24px 28px 34px;
}

.detail-state {
  padding: 80px 24px;
  text-align: center;
  font-size: 17px;
  color: var(--kiosk-text-2);
}

.detail-state__retry {
  margin-top: 18px;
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

.detail-hero {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(280px, 0.95fr);
  gap: 20px;
  padding: 22px 24px;
  border-radius: 22px;
  background: linear-gradient(125deg, rgba(16, 40, 92, 0.78) 0%, rgba(12, 28, 66, 0.85) 60%, rgba(56, 36, 118, 0.45) 100%);
  border: 1px solid rgba(56, 189, 248, 0.34);
  margin-bottom: 20px;
}

.detail-hero__left {
  display: flex;
  gap: 18px;
  align-items: flex-start;
  min-width: 0;
}

.detail-hero__icon {
  width: 70px;
  height: 70px;
  border-radius: 18px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #ffffff;
  flex-shrink: 0;
}

.detail-hero__text {
  flex: 1;
  min-width: 0;
}

.detail-hero__pills {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
}

.detail-pill {
  padding: 4px 12px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 600;
}

.detail-pill--cyan {
  background: rgba(6, 182, 212, 0.24);
  border: 1px solid rgba(34, 211, 238, 0.42);
  color: #67e8f9;
}

.detail-pill--blue {
  background: rgba(59, 130, 246, 0.24);
  border: 1px solid rgba(96, 165, 250, 0.38);
  color: #bfdbfe;
}

.detail-pill--subtle {
  background: rgba(30, 41, 59, 0.65);
  border: 1px solid rgba(148, 163, 184, 0.28);
  color: #cbd5e1;
}

.detail-hero__text h2 {
  font-size: clamp(22px, 1.8vw, 28px);
  font-weight: 800;
  color: #ffffff;
  margin-bottom: 10px;
}

.detail-hero__summary {
  font-size: 15.5px;
  line-height: 1.65;
  color: var(--kiosk-text-2);
  margin-bottom: 14px;
}

.detail-hero__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.detail-booth-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 18px 20px;
  border-radius: 18px;
  background: rgba(7, 19, 48, 0.82);
  border: 1px solid rgba(34, 211, 238, 0.36);
}

.detail-booth-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.detail-booth-card__no {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 26px;
  font-weight: 900;
  color: var(--kiosk-cyan);
  line-height: 1;
}

.detail-booth-card__zone {
  padding: 4px 12px;
  border-radius: 999px;
  background: rgba(139, 92, 246, 0.24);
  border: 1px solid rgba(167, 139, 250, 0.4);
  color: #ddd6fe;
  font-size: 12.5px;
  font-weight: 600;
}

.detail-booth-card__name {
  font-size: 17px;
  font-weight: 700;
  color: #ffffff;
}

.detail-booth-card__loc {
  font-size: 14px;
  color: #93c5fd;
}

.detail-booth-card__intro {
  font-size: 13.5px;
  line-height: 1.55;
  color: var(--kiosk-text-3);
  margin-top: 2px;
}

.detail-booth-card__btn {
  margin-top: auto;
  padding-top: 4px;
  min-height: 46px;
  border-radius: 999px;
  border: none;
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  font-size: 14.5px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  cursor: pointer;
  box-shadow: 0 6px 20px rgba(37, 99, 235, 0.4);
}

.detail-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(300px, 0.95fr);
  gap: 20px;
  align-items: start;
}

.detail-main,
.detail-side {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.info-card {
  padding: 20px 22px;
  border-radius: 18px;
  background: rgba(12, 28, 66, 0.72);
  border: 1px solid rgba(56, 189, 248, 0.2);
  color: var(--kiosk-text-2);
  font-size: 15px;
  line-height: 1.75;
}

.info-card h3 {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 17px;
  font-weight: 700;
  color: #ffffff;
  margin-bottom: 12px;
}

.kv-stack {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.kv-item {
  padding: 11px 14px;
  border-radius: 12px;
  background: rgba(7, 18, 44, 0.65);
  border: 1px solid rgba(56, 189, 248, 0.14);
}

.kv-item strong {
  color: #93c5fd;
}

.expert-cards {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.expert-card {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  padding: 14px;
  border-radius: 14px;
  background: rgba(7, 18, 44, 0.72);
  border: 1px solid rgba(56, 189, 248, 0.18);
}

.expert-card__avatar {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  font-size: 17px;
  font-weight: 800;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.expert-card__head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 4px;
}

.expert-card__head strong {
  font-size: 16px;
  color: #ffffff;
}

.expert-card__head span {
  font-size: 13px;
  color: var(--kiosk-cyan);
}

.expert-card__meta {
  font-size: 13.5px;
  color: var(--kiosk-text-3);
  line-height: 1.5;
}

.info-card--ai {
  border-color: rgba(139, 92, 246, 0.36);
  background: linear-gradient(160deg, rgba(17, 35, 82, 0.85) 0%, rgba(30, 24, 78, 0.78) 100%);
}

.ai-tip {
  font-size: 13.5px;
  color: var(--kiosk-text-3);
  margin-bottom: 12px;
}

.suggest-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.suggest-btn {
  width: 100%;
  min-height: 48px;
  display: flex;
  align-items: center;
  gap: 10px;
  text-align: left;
  padding: 10px 14px;
  border-radius: 14px;
  border: 1px solid rgba(96, 165, 250, 0.3);
  background: rgba(9, 22, 54, 0.76);
  color: #e6f2ff;
  font-size: 14.5px;
  line-height: 1.45;
  cursor: pointer;
  transition: border-color 0.2s, background 0.2s, transform 0.14s;
}

.suggest-btn:hover {
  border-color: var(--kiosk-cyan);
  background: rgba(24, 54, 118, 0.88);
}

.suggest-btn:active {
  transform: scale(0.985);
}

.suggest-btn__num {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: rgba(56, 189, 248, 0.22);
  color: var(--kiosk-cyan);
  font-size: 12.5px;
  font-weight: 800;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.ai-open-btn {
  margin-top: 14px;
  width: 100%;
  min-height: 52px;
  border-radius: 999px;
  border: 1px solid rgba(165, 243, 252, 0.4);
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  font-size: 16px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  cursor: pointer;
  box-shadow: 0 8px 24px rgba(59, 130, 246, 0.42);
}

.drawer-fade-enter-active,
.drawer-fade-leave-active {
  transition: opacity 0.24s var(--ease-out);
}

.drawer-fade-enter-active .detail-drawer,
.drawer-fade-leave-active .detail-drawer {
  transition: transform 0.28s var(--ease-out);
}

.drawer-fade-enter-from,
.drawer-fade-leave-to {
  opacity: 0;
}

.drawer-fade-enter-from .detail-drawer,
.drawer-fade-leave-to .detail-drawer {
  transform: translateX(48px);
}

@media (max-width: 960px) {
  .detail-hero,
  .detail-grid {
    grid-template-columns: 1fr;
  }

  .detail-drawer {
    width: 100vw;
    border-radius: 0;
  }
}
</style>
