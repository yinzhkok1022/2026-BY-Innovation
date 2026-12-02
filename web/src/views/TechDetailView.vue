<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { fetchTech } from '../api'
import AppIcon from '../components/AppIcon.vue'
import ChatPanel from '../components/ChatPanel.vue'
import TechMediaGallery from '../components/TechMediaGallery.vue'
import { useChat } from '../stores/chat'
import { domainVisual } from '../utils/matchQuery'
import { formatZoneLabel } from '../utils/zonePalette'

const route = useRoute()
const router = useRouter()
const chat = useChat()

const detail = ref(null)
const notFound = ref(false)
const loadFailed = ref(false)
const loading = ref(true)

let loadSeq = 0

async function load(techId) {
  const seq = ++loadSeq
  loading.value = true
  notFound.value = false
  loadFailed.value = false
  try {
    const result = await fetchTech(techId)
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

function retryLoad() {
  if (route.params.id) load(route.params.id)
}

onMounted(() => load(route.params.id))
watch(() => route.params.id, (id) => { if (id) load(id) })

const tech = computed(() => detail.value?.tech)
const booth = computed(() => detail.value?.booth)
const experts = computed(() => detail.value?.experts || [])
const questions = computed(() => detail.value?.suggested_questions || [])
const visual = computed(() =>
  tech.value ? domainVisual(tech.value.field, tech.value.tags, tech.value.department) : null,
)
const hasLegacyHighlights = computed(() =>
  Boolean(tech.value?.core_tech || tech.value?.advantages || tech.value?.scenarios),
)
const hasPromotionInfo = computed(() =>
  Boolean(tech.value?.recommend_reason || tech.value?.promotion),
)
const hasCooperationInfo = computed(() =>
  Boolean(tech.value?.cooperation_mode || tech.value?.tech_demands),
)

function askQuestion(question) {
  if (!tech.value) return
  chat.openPanel({ id: tech.value.id, name: tech.value.name })
  chat.send(question)
}
</script>

<template>
  <div class="kiosk-subpage tech-detail">
    <div class="kiosk-subpage__inner">
      <nav class="kiosk-subpage__topbar">
        <router-link to="/" class="kiosk-back-btn">
          <AppIcon name="chevron-left" :size="18" />
          <span>返回撮合首页</span>
        </router-link>
        <span v-if="tech" class="breadcrumb__meta">
          成果编号 <strong>{{ tech.id }}</strong> · {{ tech.department }}
        </span>
      </nav>

      <div v-if="loading" class="tech-detail__state kiosk-glass">加载中…</div>
      <div v-else-if="notFound" class="tech-detail__state kiosk-glass">未找到该技术成果,可能已被移除。</div>
      <div v-else-if="loadFailed" class="tech-detail__state kiosk-glass">
        <p>详情加载失败,请稍后重试。</p>
        <button class="tech-detail__retry" @click="retryLoad">重新加载</button>
      </div>

      <template v-else-if="tech">
        <header class="tech-detail__header kiosk-glass">
          <div
            v-if="visual"
            class="tech-detail__cover"
            :style="{ background: visual.gradient, boxShadow: `0 12px 30px ${visual.glow}` }"
          >
            <span class="tech-detail__cover-id">{{ tech.id }}</span>
            <AppIcon :name="visual.icon" :size="44" />
            <span class="tech-detail__cover-field">{{ tech.field }}</span>
          </div>

          <div class="tech-detail__header-info">
            <div class="tech-detail__badges">
              <span class="tech-detail__pill tech-detail__pill--blue">{{ tech.field }}</span>
              <span class="tech-detail__pill tech-detail__pill--violet">展台 {{ tech.booth_id }}</span>
              <span class="tech-detail__dept">{{ tech.department }}</span>
              <span v-if="tech.contributor" class="tech-detail__contributor">
                第一贡献人: {{ tech.contributor }}
              </span>
            </div>
            <h1>{{ tech.name }}</h1>
            <p class="tech-detail__summary">{{ tech.summary }}</p>
            <div class="tech-detail__tags">
              <span v-for="tag in tech.tags" :key="tag" class="kiosk-tag">{{ tag }}</span>
            </div>
          </div>
        </header>

        <div class="tech-detail__body">
          <div class="tech-detail__main">
            <section v-if="tech.problems" class="answer-block kiosk-glass">
              <h3>
                <span class="icon-badge"><AppIcon name="help" :size="15" /></span>
                解决什么问题
              </h3>
              <p>{{ tech.problems }}</p>
            </section>

            <section v-if="hasLegacyHighlights" class="answer-block kiosk-glass">
              <h3>
                <span class="icon-badge icon-badge--violet"><AppIcon name="bulb" :size="15" /></span>
                核心优势与应用场景
              </h3>
              <div class="detail-kv-list">
                <p v-if="tech.core_tech" class="detail-kv"><strong>核心技术:</strong> {{ tech.core_tech }}</p>
                <p v-if="tech.advantages" class="detail-kv"><strong>技术优势:</strong> {{ tech.advantages }}</p>
                <p v-if="tech.scenarios" class="detail-kv"><strong>应用场景:</strong> {{ tech.scenarios }}</p>
              </div>
            </section>

            <section v-if="hasPromotionInfo" class="answer-block kiosk-glass">
              <h3>
                <span class="icon-badge icon-badge--violet"><AppIcon name="spark" :size="15" /></span>
                推荐理由与复制推广
              </h3>
              <div class="detail-kv-list">
                <p v-if="tech.recommend_reason" class="detail-kv">
                  <strong>推荐理由:</strong> {{ tech.recommend_reason }}
                </p>
                <p v-if="tech.promotion" class="detail-kv">
                  <strong>复制/推广情况:</strong> {{ tech.promotion }}
                </p>
              </div>
            </section>

            <section v-if="hasCooperationInfo" class="answer-block kiosk-glass">
              <h3>
                <span class="icon-badge"><AppIcon name="dept" :size="15" /></span>
                合作方式与技术诉求
              </h3>
              <div class="detail-kv-list">
                <p v-if="tech.cooperation_mode" class="detail-kv">
                  <strong>合作方式:</strong> {{ tech.cooperation_mode }}
                </p>
                <p v-if="tech.tech_demands" class="detail-kv">
                  <strong>技术方向诉求:</strong> {{ tech.tech_demands }}
                </p>
              </div>
            </section>

            <section class="answer-block kiosk-glass">
              <h3>
                <span class="icon-badge"><AppIcon name="map" :size="15" /></span>
                展台与现场专家<span v-if="experts.length">（{{ experts.length }} 位）</span>
              </h3>
              <div class="booth-box">
                <div class="booth-box__info">
                  <p class="booth-box__name">{{ booth?.name }}({{ booth?.location }})</p>
                  <p class="booth-box__no">
                    展台号: {{ booth?.id }}
                    <span v-if="booth?.zone"> · {{ formatZoneLabel(booth.zone, booth.sub_zone) }}</span>
                  </p>
                  <p class="booth-box__intro">{{ booth?.intro }}</p>
                </div>
                <button class="booth-box__go" @click="router.push('/map?booth=' + encodeURIComponent(booth?.id || ''))">
                  前往展台 →
                </button>
              </div>
              <ul class="expert-list">
                <li v-for="expert in experts" :key="expert.id" class="expert-item">
                  <span class="expert-item__avatar" aria-hidden="true">{{ expert.name.slice(0, 1) }}</span>
                  <div class="expert-item__content">
                    <div class="expert-item__head">
                      <span class="expert-item__name">{{ expert.name }}</span>
                      <span class="expert-item__title">{{ expert.title }}</span>
                    </div>
                    <div class="expert-item__meta">
                      <span class="expert-item__spec">专业方向: {{ expert.specialty }}</span>
                      <span class="expert-item__time">交流时间: {{ expert.schedule }}</span>
                      <span class="expert-item__contact">{{ expert.contact }}</span>
                    </div>
                  </div>
                </li>
              </ul>
            </section>

            <section v-if="tech.cases" class="answer-block kiosk-glass">
              <h3>
                <span class="icon-badge icon-badge--amber"><AppIcon name="trophy" :size="15" /></span>
                落地案例
              </h3>
              <p>{{ tech.cases }}</p>
            </section>

            <TechMediaGallery :media="tech.media || []" />
          </div>

          <aside class="tech-detail__rail">
            <section class="suggest-card kiosk-glass">
              <h3>
                <span class="icon-badge icon-badge--violet"><AppIcon name="chat" :size="15" /></span>
                建议交流问题
              </h3>
              <p class="suggest-card__tip">点击任意问题可直接向 AI 导览追问：</p>
              <ol class="suggest-card__list">
                <li v-for="(q, i) in questions" :key="i">
                  <button type="button" class="suggest-card__q" @click="askQuestion(q)">
                    <span class="suggest-card__num">{{ i + 1 }}</span>
                    <span>{{ q }}</span>
                  </button>
                </li>
              </ol>
              <button class="suggest-card__ask" @click="chat.openPanel({ id: tech.id, name: tech.name })">
                <AppIcon name="spark" :size="16" />
                有问题? 问 AI
              </button>
            </section>
          </aside>
        </div>
      </template>
    </div>

    <ChatPanel />
  </div>
</template>

<style scoped>
.breadcrumb__meta {
  font-size: 14px;
  color: var(--kiosk-text-2);
  padding: 6px 16px;
  border-radius: 999px;
  background: rgba(12, 29, 68, 0.72);
  border: 1px solid rgba(56, 189, 248, 0.22);
}

.breadcrumb__meta strong {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  color: var(--kiosk-cyan);
}

.tech-detail__state {
  padding: 64px 24px;
  text-align: center;
  font-size: 16px;
  color: var(--kiosk-text-2);
}

.tech-detail__retry {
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

.tech-detail__header {
  display: flex;
  align-items: center;
  gap: 24px;
  padding: 24px 26px;
  margin-bottom: 22px;
}

.tech-detail__cover {
  width: 152px;
  height: 152px;
  flex-shrink: 0;
  border-radius: 22px;
  padding: 14px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: space-between;
  color: #ffffff;
  border: 1px solid rgba(255, 255, 255, 0.26);
}

.tech-detail__cover-id {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  opacity: 0.88;
}

.tech-detail__cover-field {
  font-size: 13px;
  font-weight: 700;
}

.tech-detail__header-info {
  flex: 1;
  min-width: 0;
}

.tech-detail__badges {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
}

.tech-detail__pill {
  padding: 4px 12px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 600;
}

.tech-detail__pill--blue {
  background: rgba(6, 182, 212, 0.24);
  border: 1px solid rgba(34, 211, 238, 0.42);
  color: #67e8f9;
}

.tech-detail__pill--violet {
  background: rgba(139, 92, 246, 0.24);
  border: 1px solid rgba(167, 139, 250, 0.42);
  color: #ddd6fe;
}

.tech-detail__dept {
  font-size: 13.5px;
  color: #93c5fd;
  font-weight: 600;
}

.tech-detail__contributor {
  font-size: 13px;
  color: var(--kiosk-text-2);
  padding: 3px 12px;
  border-radius: 999px;
  background: rgba(15, 34, 78, 0.72);
  border: 1px solid rgba(96, 165, 250, 0.24);
}

.tech-detail__header h1 {
  color: #ffffff;
  font-size: clamp(24px, 2vw, 30px);
  font-weight: 800;
  margin-bottom: 10px;
}

.tech-detail__summary {
  font-size: 15.5px;
  line-height: 1.7;
  color: var(--kiosk-text-2);
  margin-bottom: 14px;
}

.tech-detail__tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.tech-detail__body {
  display: flex;
  gap: 22px;
  align-items: flex-start;
}

.tech-detail__main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.answer-block {
  padding: 22px 24px;
  color: var(--kiosk-text-2);
  font-size: 15px;
  line-height: 1.8;
}

.answer-block h3 {
  display: flex;
  align-items: center;
  gap: 10px;
  color: #ffffff;
  font-size: 17px;
  font-weight: 700;
  margin-bottom: 14px;
}

.detail-kv-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.detail-kv {
  background: rgba(7, 18, 44, 0.68);
  border: 1px solid rgba(56, 189, 248, 0.14);
  border-radius: 12px;
  padding: 12px 16px;
}

.answer-block strong {
  color: #93c5fd;
}

.booth-box {
  display: flex;
  align-items: center;
  gap: 16px;
  background: linear-gradient(95deg, rgba(14, 165, 233, 0.16) 0%, rgba(124, 58, 237, 0.16) 100%);
  border: 1px solid rgba(56, 189, 248, 0.3);
  border-radius: 16px;
  padding: 18px 20px;
  margin-bottom: 14px;
}

.booth-box__info {
  flex: 1;
}

.booth-box__name {
  color: #ffffff;
  font-weight: 700;
  font-size: 16.5px;
}

.booth-box__no {
  color: var(--kiosk-cyan);
  font-weight: 700;
  font-size: 14px;
  margin-top: 3px;
}

.booth-box__intro {
  font-size: 14px;
  color: var(--kiosk-text-3);
  margin-top: 4px;
}

.booth-box__go {
  flex-shrink: 0;
  min-height: 46px;
  border: none;
  border-radius: 999px;
  padding: 0 22px;
  color: #ffffff;
  font-size: 14.5px;
  font-weight: 700;
  cursor: pointer;
  background: var(--kiosk-grad-cta);
  box-shadow: 0 6px 20px rgba(37, 99, 235, 0.4);
}

.expert-list {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.expert-item {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  background: rgba(7, 18, 44, 0.68);
  border: 1px solid rgba(56, 189, 248, 0.16);
  border-radius: 14px;
  padding: 14px 16px;
  font-size: 14px;
}

.expert-item__avatar {
  width: 42px;
  height: 42px;
  border-radius: 50%;
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  font-weight: 800;
  font-size: 16px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.expert-item__content {
  flex: 1;
  min-width: 0;
}

.expert-item__head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 4px;
}

.expert-item__name {
  font-weight: 700;
  color: #ffffff;
  font-size: 15.5px;
}

.expert-item__title {
  font-size: 13px;
  color: var(--kiosk-cyan);
  font-weight: 600;
}

.expert-item__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  font-size: 13.5px;
  color: var(--kiosk-text-3);
}

.tech-detail__rail {
  width: 340px;
  flex-shrink: 0;
}

.suggest-card {
  position: sticky;
  top: 24px;
  padding: 22px;
}

.suggest-card h3 {
  display: flex;
  align-items: center;
  gap: 9px;
  color: #ffffff;
  font-size: 16.5px;
  font-weight: 700;
  margin-bottom: 8px;
}

.suggest-card__tip {
  font-size: 13px;
  color: var(--kiosk-text-3);
  margin-bottom: 14px;
}

.suggest-card__list {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.suggest-card__q {
  width: 100%;
  min-height: 48px;
  display: flex;
  align-items: center;
  gap: 10px;
  text-align: left;
  padding: 10px 14px;
  border-radius: 14px;
  border: 1px solid rgba(56, 189, 248, 0.26);
  background: rgba(9, 22, 54, 0.78);
  color: #eaf4ff;
  font-size: 14px;
  line-height: 1.5;
  cursor: pointer;
  transition: border-color 0.2s, background 0.2s;
}

.suggest-card__q:hover {
  border-color: var(--kiosk-cyan);
  background: rgba(24, 54, 118, 0.88);
}

.suggest-card__num {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: rgba(56, 189, 248, 0.22);
  color: var(--kiosk-cyan);
  font-size: 12px;
  font-weight: 800;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.suggest-card__ask {
  margin-top: 16px;
  width: 100%;
  min-height: 50px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  border: none;
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  border-radius: 999px;
  font-size: 15.5px;
  font-weight: 700;
  cursor: pointer;
  box-shadow: 0 8px 24px rgba(37, 99, 235, 0.42);
}

@media (max-width: 960px) {
  .tech-detail__header,
  .tech-detail__body {
    flex-direction: column;
    align-items: stretch;
  }

  .tech-detail__rail {
    width: 100%;
  }
}
</style>
