<script setup>
import { computed } from 'vue'
import AppIcon from './AppIcon.vue'
import photoT001 from '../assets/img/tech-t001.jpg'
import photoT002 from '../assets/img/tech-t002.jpg'
import photoT003 from '../assets/img/tech-t003.jpg'

const props = defineProps({
  card: { type: Object, required: true },
})

const emit = defineEmits(['detail'])

// 示意图裁剪照片仅覆盖前三项演示技术,其余技术呈现精致科技纹理占位封面
const techPhotos = { T001: photoT001, T002: photoT002, T003: photoT003 }
const photo = computed(() => techPhotos[props.card.tech_id] || '')

const gradients = [
  'linear-gradient(135deg, #21379c 0%, #4b5ce0 52%, #7b5cff 100%)',
  'linear-gradient(135deg, #1d358c 0%, #3b63f6 55%, #8b5cf6 100%)',
  'linear-gradient(135deg, #1e2f78 0%, #3d52c9 55%, #22b8cf 100%)',
  'linear-gradient(135deg, #35248a 0%, #6445d6 55%, #4c6fff 100%)',
  'linear-gradient(135deg, #1b3b7a 0%, #2b6cb0 55%, #667eea 100%)',
  'linear-gradient(135deg, #2b297a 0%, #5b48d6 55%, #9f7aea 100%)',
]

function hashCode(str) {
  let h = 0
  for (const ch of str) h = (h * 31 + ch.charCodeAt(0)) | 0
  return Math.abs(h)
}

const gradient = computed(() =>
  gradients[hashCode(String(props.card.tech_id || '')) % gradients.length],
)
const coverTag = computed(() => (props.card.tags && props.card.tags[0]) || '创新技术')
const rankClass = computed(() => {
  if (props.card.rank === 1) return 'tech-card__rank--1'
  if (props.card.rank === 2) return 'tech-card__rank--2'
  if (props.card.rank === 3) return 'tech-card__rank--3'
  return ''
})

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
    <div class="tech-card__media" :style="{ background: gradient }" @click="emit('detail', card.tech_id)">
      <img v-if="photo" class="tech-card__img" :src="photo" :alt="card.name" />
      <div v-else class="tech-card__placeholder">
        <div class="tech-card__grid" aria-hidden="true" />
        <div class="tech-card__orb" aria-hidden="true" />
        <div class="tech-card__ph-top">
          <span class="tech-card__ph-tag">{{ coverTag }}</span>
          <span class="tech-card__ph-id">{{ card.tech_id }}</span>
        </div>
        <div class="tech-card__ph-bottom">
          <span class="tech-card__ph-icon">
            <AppIcon name="cpu" :size="20" />
          </span>
          <span class="tech-card__ph-dept">{{ card.department }}</span>
        </div>
      </div>

      <span
        v-if="card.rank"
        :class="['tech-card__rank', rankClass]"
      >{{ card.rank }}</span>
    </div>

    <div class="tech-card__body">
      <h3 class="tech-card__name" @click="emit('detail', card.tech_id)">{{ card.name }}</h3>
      <div class="tech-card__tags">
        <span v-for="tag in card.tags" :key="tag" class="tag-pill">{{ tag }}</span>
      </div>
      <p class="tech-card__summary">{{ card.summary }}</p>
      <p v-if="safeReason" class="tech-card__reason">
        <AppIcon name="spark" :size="13" class="tech-card__reason-icon" />
        <span>{{ safeReason }}</span>
      </p>
      <div class="tech-card__meta">
        <span class="tech-card__meta-item">
          <AppIcon name="booth" :size="14" class="tech-card__meta-icon" />
          展台号: <strong class="tech-card__booth-chip">{{ card.booth_id }}</strong>
        </span>
        <span class="tech-card__meta-item">
          <AppIcon name="dept" :size="14" class="tech-card__meta-icon" />
          所属部门: {{ card.department }}
        </span>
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
  border: 1px solid var(--border-subtle);
  border-radius: 16px;
  padding: 16px 18px;
  box-shadow: var(--shadow-sm);
  transition: transform 0.24s var(--ease-out), box-shadow 0.24s var(--ease-out), border-color 0.24s;
}

.tech-card:hover {
  transform: translateY(-2px);
  border-color: var(--border-strong);
  box-shadow: 0 14px 32px rgba(45, 62, 145, 0.11);
}

.tech-card__media {
  position: relative;
  width: 200px;
  height: 138px;
  flex-shrink: 0;
  border-radius: 12px;
  overflow: hidden;
  cursor: pointer;
}

.tech-card__img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  transition: transform 0.45s var(--ease-out);
}

.tech-card:hover .tech-card__img,
.tech-card:hover .tech-card__placeholder {
  transform: scale(1.04);
}

.tech-card__placeholder {
  position: relative;
  width: 100%;
  height: 100%;
  padding: 13px 14px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  color: #ffffff;
  transition: transform 0.45s var(--ease-out);
}

.tech-card__grid {
  position: absolute;
  inset: 0;
  opacity: 0.22;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.45) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.45) 1px, transparent 1px);
  background-size: 20px 20px;
}

.tech-card__orb {
  position: absolute;
  top: -18px;
  right: -18px;
  width: 92px;
  height: 92px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(165, 198, 255, 0.55) 0%, transparent 70%);
}

.tech-card__ph-top,
.tech-card__ph-bottom {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.tech-card__ph-tag {
  padding: 3px 9px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.16);
  backdrop-filter: blur(4px);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.4px;
}

.tech-card__ph-id {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11px;
  color: rgba(255, 255, 255, 0.78);
}

.tech-card__ph-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.18);
  border: 1px solid rgba(255, 255, 255, 0.22);
}

.tech-card__ph-dept {
  font-size: 12px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.88);
}

.tech-card__rank {
  position: absolute;
  top: 10px;
  left: 10px;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: #8b93a7;
  color: #fff;
  font-weight: 700;
  font-size: 13.5px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1.5px solid rgba(255, 255, 255, 0.55);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25);
}

.tech-card__rank--1 {
  background: linear-gradient(135deg, #fbbf24 0%, #f59e0b 100%);
  box-shadow: 0 4px 14px rgba(245, 158, 11, 0.45);
}

.tech-card__rank--2 {
  background: linear-gradient(135deg, #94a3b8 0%, #64748b 100%);
  box-shadow: 0 4px 14px rgba(100, 116, 139, 0.4);
}

.tech-card__rank--3 {
  background: linear-gradient(135deg, #fb923c 0%, #ea580c 100%);
  box-shadow: 0 4px 14px rgba(234, 88, 12, 0.4);
}

.tech-card__body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.tech-card__name {
  font-size: 17.5px;
  font-weight: 700;
  color: var(--ink-900);
  margin-bottom: 8px;
  cursor: pointer;
  transition: color 0.2s;
}

.tech-card__name:hover {
  color: var(--primary);
}

.tech-card__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-bottom: 9px;
}

.tech-card__summary {
  font-size: 13.5px;
  color: var(--ink-600);
  line-height: 1.65;
  margin-bottom: 8px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.tech-card__reason {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  font-size: 12.5px;
  color: #4f42b5;
  line-height: 1.6;
  margin-bottom: 10px;
  padding: 6px 10px;
  border-radius: 0 8px 8px 0;
  border-left: 3px solid var(--accent);
  background: linear-gradient(90deg, rgba(123, 92, 255, 0.09) 0%, rgba(76, 111, 255, 0.03) 100%);
}

.tech-card__reason-icon {
  color: var(--accent);
  margin-top: 3px;
}

.tech-card__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  font-size: 12.5px;
  color: var(--ink-500);
}

.tech-card__meta-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.tech-card__meta-icon {
  color: var(--brand-purple);
}

.tech-card__booth-chip {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  font-weight: 700;
  color: #3f51b5;
  background: #eef1ff;
  padding: 1px 7px;
  border-radius: 5px;
}

.tech-card__actions {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.btn-detail {
  border: 1.5px solid rgba(99, 85, 216, 0.65);
  color: var(--brand-purple);
  background: transparent;
  border-radius: 999px;
  padding: 9px 20px;
  font-size: 13.5px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.22s var(--ease-out), color 0.22s, border-color 0.22s, box-shadow 0.22s, transform 0.22s;
  white-space: nowrap;
}

.btn-detail:hover {
  background: var(--grad-primary);
  border-color: transparent;
  color: #fff;
  box-shadow: 0 6px 16px rgba(76, 111, 255, 0.3);
  transform: translateY(-1px);
}

@media (max-width: 720px) {
  .tech-card {
    flex-direction: column;
  }

  .tech-card__media {
    width: 100%;
    height: 160px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .tech-card,
  .tech-card__img,
  .tech-card__placeholder,
  .btn-detail {
    transition: none;
  }
}
</style>
