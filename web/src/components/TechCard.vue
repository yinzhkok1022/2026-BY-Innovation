<script setup>
import { computed } from 'vue'
import { useFavorites } from '../stores/favorites'
import photoT001 from '../assets/img/tech-t001.jpg'
import photoT002 from '../assets/img/tech-t002.jpg'
import photoT003 from '../assets/img/tech-t003.jpg'

const props = defineProps({
  card: { type: Object, required: true },
})

const emit = defineEmits(['detail', 'favorite'])

const favorites = useFavorites()
const favorited = computed(() => favorites.has(props.card.tech_id))

// 示意图裁剪照片仅覆盖前三项演示技术,其余技术回退渐变占位
// 派生值用 computed:卡片复用/切换时随 props 响应式更新,tech_id 缺失也不抛错
const techPhotos = { T001: photoT001, T002: photoT002, T003: photoT003 }
const photo = computed(() => techPhotos[props.card.tech_id] || '')

function onFavorite() {
  favorites.toggle(props.card.tech_id)
  emit('favorite', props.card.tech_id)
}

const gradients = [
  'linear-gradient(135deg, #2563eb, #7b5cff)',
  'linear-gradient(135deg, #4c6fff, #a855f7)',
  'linear-gradient(135deg, #1e3a8a, #4c6fff)',
  'linear-gradient(135deg, #6d28d9, #4c6fff)',
  'linear-gradient(135deg, #312e81, #7b5cff)',
  'linear-gradient(135deg, #4338ca, #22d3ee)',
]

function hashCode(str) {
  let h = 0
  for (const ch of str) h = (h * 31 + ch.charCodeAt(0)) | 0
  return Math.abs(h)
}

const gradient = computed(() =>
  gradients[hashCode(String(props.card.tech_id || '')) % gradients.length],
)
const initial = computed(() => String(props.card.name || '').slice(0, 2))
const badgeColors = { 1: '#f5a623', 2: '#8b93a7', 3: '#e8843c' }

// 理由文案的展示兜底:后端已做事实白名单打码,这里再限制长度,
// 防止旧数据或绕过接口的卡片把超长文案挤进布局。
const REASON_DISPLAY_MAX = 161
const safeReason = computed(() => {
  const text = String(props.card.reason || '')
  return text.length > REASON_DISPLAY_MAX ? text.slice(0, REASON_DISPLAY_MAX) + '…' : text
})
</script>

<template>
  <article class="tech-card">
    <div class="tech-card__media" :style="{ background: gradient }">
      <img v-if="photo" class="tech-card__img" :src="photo" :alt="card.name" />
      <span v-else class="tech-card__initial">{{ initial }}</span>
      <button
        class="tech-card__fav"
        :title="favorited ? '取消收藏' : '收藏'"
        @click="onFavorite"
      >
        <svg viewBox="0 0 24 24" :class="['fav-icon', { 'fav-icon--on': favorited }]" aria-hidden="true">
          <path d="M12 4l2.4 4.9 5.4.8-3.9 3.8.9 5.4-4.8-2.5-4.8 2.5.9-5.4L4.2 9.7l5.4-.8z" />
        </svg>
      </button>
      <span
        v-if="card.rank"
        class="tech-card__rank"
        :style="{ background: badgeColors[card.rank] || '#8b93a7' }"
      >{{ card.rank }}</span>
    </div>
    <div class="tech-card__body">
      <h3 class="tech-card__name">{{ card.name }}</h3>
      <div class="tech-card__tags">
        <span v-for="tag in card.tags" :key="tag" class="tag-pill">{{ tag }}</span>
      </div>
      <p class="tech-card__summary">{{ card.summary }}</p>
      <p v-if="safeReason" class="tech-card__reason">✦ {{ safeReason }}</p>
      <div class="tech-card__meta">
        <span>🏢 展台号: {{ card.booth_id }}</span>
        <span>👥 所属部门: {{ card.department }}</span>
      </div>
    </div>
    <div class="tech-card__actions">
      <button class="btn-detail" @click="emit('detail', card.tech_id)">查看详情 →</button>
    </div>
  </article>
</template>

<style scoped>
.tech-card {
  display: flex;
  align-items: stretch;
  gap: 20px;
  background: var(--card);
  border-radius: 16px;
  padding: 18px;
  box-shadow: 0 2px 10px rgba(30, 45, 110, 0.08);
}

.tech-card__media {
  position: relative;
  width: 200px;
  height: 140px;
  flex-shrink: 0;
  border-radius: 12px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}

.tech-card__img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.tech-card__initial {
  font-size: 40px;
  font-weight: 800;
  color: rgba(255, 255, 255, 0.55);
  letter-spacing: 4px;
}

.tech-card__rank {
  position: absolute;
  top: 10px;
  left: 10px;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  color: #fff;
  font-weight: 700;
  font-size: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.25);
}

.tech-card__fav {
  position: absolute;
  top: 10px;
  right: 10px;
  border: none;
  background: rgba(255, 255, 255, 0.85);
  border-radius: 50%;
  width: 30px;
  height: 30px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: transform 0.15s;
}

.tech-card__fav:hover {
  transform: scale(1.1);
}

.fav-icon {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: #8b93a7;
  stroke-width: 1.8;
}

.fav-icon--on {
  fill: #f5a623;
  stroke: #f5a623;
}

.tech-card__body {
  flex: 1;
  min-width: 0;
}

.tech-card__name {
  font-size: 18px;
  font-weight: 700;
  color: #1f2a55;
  margin-bottom: 8px;
}

.tech-card__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
}

.tech-card__summary {
  font-size: 14px;
  color: #55618c;
  line-height: 1.7;
  margin-bottom: 8px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.tech-card__reason {
  font-size: 13px;
  color: #6d5bd0;
  line-height: 1.7;
  margin-bottom: 8px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.tech-card__meta {
  display: flex;
  gap: 24px;
  font-size: 13px;
  color: #4a5580;
}

.tech-card__actions {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.btn-detail {
  border: 1.5px solid #6d5bd0;
  color: #6d5bd0;
  background: transparent;
  border-radius: 999px;
  padding: 10px 22px;
  font-size: 14px;
  cursor: pointer;
  transition: background 0.2s, color 0.2s;
  white-space: nowrap;
}

.btn-detail:hover {
  background: #6d5bd0;
  color: #fff;
}
</style>
