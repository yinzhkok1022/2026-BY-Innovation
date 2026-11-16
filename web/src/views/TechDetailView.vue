<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { fetchTech } from '../api'
import { useFavorites } from '../stores/favorites'
import { useChat } from '../stores/chat'
import ChatPanel from '../components/ChatPanel.vue'

const route = useRoute()
const router = useRouter()
const favorites = useFavorites()
const chat = useChat()

const detail = ref(null)
const notFound = ref(false)
const loadFailed = ref(false)
const loading = ref(true)

// 请求序号:快速切换技术时,慢响应不得覆盖后发起的详情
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
    // 404 是确定性的"不存在",其余(网络/超时/5xx)给可重试的错误态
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
const favorited = computed(() => !!tech.value && favorites.has(tech.value.id))

function toggleFavorite() {
  if (tech.value) favorites.toggle(tech.value.id)
}
</script>

<template>
  <div class="tech-detail">
    <nav class="breadcrumb">
      <router-link to="/">← 返回首页</router-link>
    </nav>

    <p v-if="loading" class="tech-detail__loading">加载中…</p>
    <p v-else-if="notFound" class="tech-detail__missing">未找到该技术成果,可能已被移除。</p>
    <div v-else-if="loadFailed" class="tech-detail__missing">
      <p>详情加载失败,请稍后重试。</p>
      <button class="tech-detail__retry" @click="retryLoad">重新加载</button>
    </div>

    <template v-else-if="tech">
      <header class="tech-detail__header">
        <h1>{{ tech.name }}</h1>
        <div class="tech-detail__tags">
          <span v-for="tag in tech.tags" :key="tag" class="tag-pill">{{ tag }}</span>
        </div>
      </header>

      <div class="tech-detail__body">
        <div class="tech-detail__main">
          <section class="answer-block">
            <h3>❓ 解决什么问题</h3>
            <p>{{ tech.problems }}</p>
          </section>

          <section class="answer-block">
            <h3>💡 核心优势与应用场景</h3>
            <p><strong>核心技术:</strong>{{ tech.core_tech }}</p>
            <p><strong>技术优势:</strong>{{ tech.advantages }}</p>
            <p><strong>应用场景:</strong>{{ tech.scenarios }}</p>
          </section>

          <section class="answer-block">
            <h3>📍 去哪个展台找谁</h3>
            <div class="booth-box">
              <div class="booth-box__info">
                <p class="booth-box__name">{{ booth?.name }}({{ booth?.location }})</p>
                <p class="booth-box__no">展台号: {{ booth?.id }}</p>
                <p class="booth-box__intro">{{ booth?.intro }}</p>
              </div>
              <button class="booth-box__go" @click="router.push('/map?booth=' + encodeURIComponent(booth?.id || ''))">
                前往展台 →
              </button>
            </div>
            <ul class="expert-list">
              <li v-for="expert in experts" :key="expert.id" class="expert-item">
                <span class="expert-item__name">{{ expert.name }}</span>
                <span class="expert-item__title">{{ expert.title }}</span>
                <span class="expert-item__spec">专业方向: {{ expert.specialty }}</span>
                <span class="expert-item__time">交流时间: {{ expert.schedule }}</span>
                <span class="expert-item__contact">{{ expert.contact }}</span>
              </li>
            </ul>
          </section>

          <section class="answer-block">
            <h3>🏆 落地案例</h3>
            <p>{{ tech.cases }}</p>
          </section>
        </div>

        <aside class="tech-detail__rail">
          <section class="suggest-card">
            <h3>💬 建议交流问题</h3>
            <ol>
              <li v-for="(q, i) in questions" :key="i">{{ q }}</li>
            </ol>
            <button class="suggest-card__fav" :class="{ 'suggest-card__fav--on': favorited }" @click="toggleFavorite">
              {{ favorited ? '★ 已收藏' : '☆ 收藏该技术' }}
            </button>
            <button class="suggest-card__ask" @click="chat.openPanel({ id: tech.id, name: tech.name })">
              💬 有问题?问 AI
            </button>
          </section>
        </aside>
      </div>
    </template>

    <ChatPanel />
  </div>
</template>

<style scoped>
.tech-detail {
  color: #b9c2ea;
  max-width: 1080px;
}

.breadcrumb {
  margin-bottom: 16px;
}

.breadcrumb a {
  color: #9fb0ea;
  text-decoration: none;
  font-size: 14px;
}

.breadcrumb a:hover {
  color: #ffffff;
}

.tech-detail__loading,
.tech-detail__missing {
  padding: 40px 0;
}

.tech-detail__retry {
  margin-top: 12px;
  padding: 6px 18px;
  border: 1px solid #6d5bd0;
  border-radius: 999px;
  background: transparent;
  color: #6d5bd0;
  cursor: pointer;
}

.tech-detail__retry:hover {
  background: rgba(109, 91, 208, 0.15);
}

.tech-detail__header {
  margin-bottom: 20px;
}

.tech-detail__header h1 {
  color: #ffffff;
  font-size: 26px;
  margin-bottom: 12px;
}

.tech-detail__tags {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.tech-detail__body {
  display: flex;
  gap: 24px;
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
  background: var(--card);
  border-radius: 16px;
  padding: 20px 24px;
  color: #4a5580;
  line-height: 1.8;
}

.answer-block h3 {
  color: #1f2a55;
  font-size: 16px;
  margin-bottom: 10px;
}

.answer-block p {
  margin-bottom: 6px;
}

.answer-block strong {
  color: #2b3a8f;
}

.booth-box {
  display: flex;
  align-items: center;
  gap: 16px;
  background: #f3f5ff;
  border-radius: 12px;
  padding: 14px 18px;
  margin-bottom: 12px;
}

.booth-box__info {
  flex: 1;
}

.booth-box__name {
  color: #1f2a55;
  font-weight: 600;
}

.booth-box__no {
  color: #6d5bd0;
  font-weight: 600;
  font-size: 14px;
}

.booth-box__intro {
  font-size: 13px;
  color: #7a85a8;
}

.booth-box__go {
  flex-shrink: 0;
  border: none;
  border-radius: 999px;
  padding: 10px 20px;
  color: #fff;
  font-size: 14px;
  cursor: pointer;
  background: linear-gradient(90deg, var(--primary), var(--accent));
}

.booth-box__go:hover {
  filter: brightness(1.1);
}

.expert-list {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.expert-item {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
  background: #f8f9ff;
  border-radius: 10px;
  padding: 10px 14px;
  font-size: 14px;
}

.expert-item__name {
  font-weight: 700;
  color: #1f2a55;
}

.expert-item__title {
  color: #2b3a8f;
}

.expert-item__spec,
.expert-item__time,
.expert-item__contact {
  color: #6a76a0;
}

.tech-detail__rail {
  width: 300px;
  flex-shrink: 0;
}

.suggest-card {
  background: var(--card);
  border-radius: 16px;
  padding: 20px;
  color: #4a5580;
}

.suggest-card h3 {
  color: #1f2a55;
  font-size: 16px;
  margin-bottom: 12px;
}

.suggest-card ol {
  padding-left: 20px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  line-height: 1.7;
  font-size: 14px;
}

.suggest-card__fav {
  margin-top: 16px;
  width: 100%;
  border: 1.5px solid #6d5bd0;
  background: transparent;
  color: #6d5bd0;
  border-radius: 999px;
  padding: 10px 0;
  font-size: 14px;
  cursor: pointer;
}

.suggest-card__fav:hover {
  background: #6d5bd0;
  color: #fff;
}

.suggest-card__fav--on {
  background: #6d5bd0;
  color: #fff;
  border-color: #6d5bd0;
}

.suggest-card__ask {
  margin-top: 10px;
  width: 100%;
  border: none;
  background: linear-gradient(90deg, var(--primary), var(--accent));
  color: #fff;
  border-radius: 999px;
  padding: 10px 0;
  font-size: 14px;
  cursor: pointer;
}

.suggest-card__ask:hover {
  filter: brightness(1.08);
}
</style>
