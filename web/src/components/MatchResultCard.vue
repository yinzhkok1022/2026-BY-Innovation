<script setup>
import { computed } from 'vue'
import AppIcon from './AppIcon.vue'
import { cardSourceMeta, domainVisual } from '../utils/matchQuery'

const props = defineProps({
  card: { type: Object, required: true },
  isBest: { type: Boolean, default: false },
  isMatched: { type: Boolean, default: false },
  refining: { type: Boolean, default: false },
})

const emit = defineEmits(['detail'])

const sourceMeta = computed(() =>
  props.isMatched ? cardSourceMeta(props.card.match_source) : null,
)

const REASON_DISPLAY_MAX = 161
const safeReason = computed(() => {
  const text = String(props.card.reason || '').trim()
  return text.length > REASON_DISPLAY_MAX ? text.slice(0, REASON_DISPLAY_MAX) + '…' : text
})

const visual = computed(() =>
  domainVisual(
    props.card.field || '',
    props.card.tags || [],
    props.card.department || '',
    props.card.name || '',
  ),
)

// SVG 圆环几何参数(r=32, 周长=2*pi*32≈201.06)
const RING_RADIUS = 31
const RING_CIRCUMFERENCE = 2 * Math.PI * RING_RADIUS
const clampedScore = computed(() => {
  const val = Number(props.card.match_score)
  if (!Number.isFinite(val)) return 0
  return Math.max(0, Math.min(100, Math.round(val)))
})
const dashOffset = computed(() => {
  const ratio = props.isMatched ? clampedScore.value / 100 : 0.78
  return RING_CIRCUMFERENCE * (1 - ratio)
})
const gradId = computed(() => `scoreRing-${props.card.tech_id || props.card.rank || 'x'}`)

function openDetail() {
  emit('detail', props.card.tech_id)
}
</script>

<template>
  <article
    :class="[
      'match-card',
      {
        'match-card--best': isBest,
        'match-card--matched': isMatched,
        'match-card--refining': refining,
      },
    ]"
    role="button"
    tabindex="0"
    :aria-label="`查看 ${card.name} 详情`"
    @click="openDetail"
    @keydown.enter.prevent="openDetail"
    @keydown.space.prevent="openDetail"
  >
    <span v-if="isBest" class="match-card__ribbon">
      <AppIcon name="spark" :size="13" />
      <span>最佳推荐</span>
    </span>

    <div
      class="match-card__icon"
      :style="{ background: visual.gradient, boxShadow: `0 10px 24px ${visual.glow}` }"
      aria-hidden="true"
    >
      <AppIcon :name="visual.icon" :size="34" />
    </div>

    <div class="match-card__body">
      <div class="match-card__top">
        <h3 class="match-card__name">{{ card.name }}</h3>
        <div class="match-card__meta">
          <span class="match-card__dept">{{ card.department }}</span>
          <span v-if="card.booth_id" class="match-card__booth">展台 {{ card.booth_id }}</span>
          <span v-if="Number(card.media_count) > 0" class="match-card__media">
            <AppIcon name="image" :size="12" />
            <span>含 {{ card.media_count }} 张图示</span>
          </span>
          <span
            v-if="sourceMeta"
            :class="['match-card__source', `match-card__source--${sourceMeta.tone}`]"
            data-testid="card-match-source"
          >
            <AppIcon :name="sourceMeta.icon" :size="11" />
            <span>{{ sourceMeta.label }}</span>
          </span>
        </div>
      </div>

      <p class="match-card__summary">{{ card.summary }}</p>

      <div v-if="(card.tags || []).length" class="match-card__tags">
        <span v-for="tag in (card.tags || []).slice(0, 4)" :key="tag" class="kiosk-tag">
          {{ tag }}
        </span>
      </div>

      <p v-if="safeReason" :class="['match-card__reason', { 'match-card__reason--best': isBest }]">
        <AppIcon name="spark" :size="14" class="match-card__reason-icon" />
        <span class="match-card__reason-text"><strong>匹配点：</strong>{{ safeReason }}</span>
      </p>
    </div>

    <div class="match-card__right">
      <div
        class="score-ring"
        :aria-label="isMatched ? `匹配度 ${clampedScore}%` : `展台 ${card.booth_id}`"
      >
        <svg viewBox="0 0 76 76" class="score-ring__svg">
          <defs>
            <linearGradient :id="gradId" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="#22d3ee" />
              <stop offset="55%" stop-color="#38bdf8" />
              <stop offset="100%" stop-color="#a855f7" />
            </linearGradient>
          </defs>
          <circle cx="38" cy="38" :r="RING_RADIUS" class="score-ring__track" />
          <circle
            cx="38"
            cy="38"
            :r="RING_RADIUS"
            class="score-ring__arc"
            :stroke="`url(#${gradId})`"
            :stroke-dasharray="RING_CIRCUMFERENCE"
            :stroke-dashoffset="dashOffset"
          />
        </svg>
        <div class="score-ring__label">
          <template v-if="isMatched">
            <span class="score-ring__val" data-testid="match-score">{{ clampedScore }}%</span>
          </template>
          <template v-else>
            <span class="score-ring__booth">{{ card.booth_id || '推荐' }}</span>
            <span class="score-ring__caption">展台</span>
          </template>
        </div>
      </div>

      <button
        type="button"
        class="match-card__detail-btn"
        @click.stop="openDetail"
      >
        <span>查看详情</span>
        <AppIcon name="chevron-right" :size="16" />
      </button>
    </div>
  </article>
</template>

<style scoped>
.match-card {
  position: relative;
  isolation: isolate;
  width: 100%;
  min-width: 0;
  overflow: hidden;
  display: flex;
  align-items: safe center;
  gap: clamp(14px, 1.5vw, 22px);
  padding: clamp(14px, 1.8vh, 20px) clamp(16px, 1.6vw, 24px);
  border-radius: 20px;
  background: var(--kiosk-card);
  border: 1.5px solid rgba(56, 189, 248, 0.24);
  box-shadow: 0 8px 22px rgba(2, 6, 23, 0.38), inset 0 1px 0 rgba(125, 211, 252, 0.14);
  cursor: pointer;
  transition: transform 0.2s var(--ease-out), border-color 0.22s, background 0.22s, box-shadow 0.22s;
  min-height: 0;
}

.match-card--refining {
  border-style: dashed;
  border-color: rgba(56, 189, 248, 0.52);
  opacity: 0.92;
}

.match-card--refining::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(
    105deg,
    transparent 24%,
    rgba(56, 189, 248, 0.1) 48%,
    rgba(168, 85, 247, 0.08) 54%,
    transparent 76%
  );
  transform: translateX(-100%);
  animation: cardRefiningSweep 2.1s ease-in-out infinite;
  pointer-events: none;
}

@keyframes cardRefiningSweep {
  0% { transform: translateX(-110%); }
  100% { transform: translateX(120%); }
}

.match-card:hover {
  transform: translateY(-2px);
  border-color: rgba(56, 189, 248, 0.58);
  background: var(--kiosk-card-hover);
  box-shadow: 0 12px 28px rgba(2, 6, 23, 0.46), 0 0 22px rgba(56, 189, 248, 0.2);
}

.match-card:active {
  transform: scale(0.992);
}

.match-card--best {
  padding-top: clamp(26px, 2.6vh, 30px);
  background: var(--kiosk-grad-best);
  border-color: var(--kiosk-border-bright);
  box-shadow:
    0 0 24px rgba(34, 211, 238, 0.24),
    0 10px 26px rgba(2, 6, 23, 0.46),
    inset 0 1px 0 rgba(165, 243, 252, 0.36);
}

.match-card__ribbon {
  position: absolute;
  top: -1px;
  left: -1px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 14px;
  border-radius: 18px 0 14px 0;
  background: linear-gradient(95deg, #06b6d4 0%, #3b82f6 65%, #7c3aed 100%);
  color: #ffffff;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.6px;
  box-shadow: 0 4px 16px rgba(14, 165, 233, 0.45);
}

.match-card__icon {
  width: clamp(58px, 4.4vw, 72px);
  height: clamp(58px, 4.4vw, 72px);
  border-radius: 18px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #ffffff;
  flex-shrink: 0;
  border: 1px solid rgba(255, 255, 255, 0.25);
}

.match-card__body {
  flex: 1 1 0;
  min-width: 0;
  overflow: visible;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.match-card__top {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 10px;
}

.match-card__name {
  min-width: 0;
  max-width: 100%;
  overflow-wrap: anywhere;
  font-size: clamp(18px, 1.35vw, 22px);
  font-weight: 800;
  color: #ffffff;
  line-height: 1.28;
}

.match-card__meta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.match-card__dept {
  font-size: 13px;
  font-weight: 600;
  color: #93c5fd;
  padding: 2px 10px;
  border-radius: 999px;
  background: rgba(30, 64, 175, 0.36);
  border: 1px solid rgba(96, 165, 250, 0.28);
}

.match-card__booth {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12.5px;
  font-weight: 700;
  color: #67e8f9;
  padding: 2px 9px;
  border-radius: 999px;
  background: rgba(8, 145, 178, 0.24);
  border: 1px solid rgba(34, 211, 238, 0.36);
}

.match-card__media {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  font-weight: 600;
  color: #ddd6fe;
  padding: 2px 9px;
  border-radius: 999px;
  background: rgba(139, 92, 246, 0.24);
  border: 1px solid rgba(167, 139, 250, 0.36);
}

.match-card__source {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11.5px;
  font-weight: 700;
  padding: 2px 9px;
  border-radius: 999px;
  white-space: nowrap;
}

.match-card__source--llm {
  color: #67e8f9;
  background: rgba(6, 182, 212, 0.2);
  border: 1px solid rgba(34, 211, 238, 0.45);
}

.match-card__source--semantic {
  color: #e9d5ff;
  background: rgba(139, 92, 246, 0.26);
  border: 1px solid rgba(192, 132, 252, 0.5);
}

.match-card__source--coarse {
  color: #93c5fd;
  background: rgba(30, 58, 138, 0.34);
  border: 1px dashed rgba(96, 165, 250, 0.42);
}

.match-card__source--fallback {
  color: #fcd34d;
  background: rgba(180, 83, 9, 0.24);
  border: 1px solid rgba(251, 191, 36, 0.48);
}

.match-card__summary {
  font-size: clamp(13.5px, 0.95vw, 15px);
  color: var(--kiosk-text-2);
  line-height: 1.45;
  display: -webkit-box;
  -webkit-line-clamp: 1;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.match-card__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

.match-card__reason {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  min-width: 0;
  max-width: 100%;
  font-size: 13.5px;
  line-height: 1.45;
  color: #bae6fd;
}

.match-card__reason-text {
  flex: 1 1 0;
  min-width: 0;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.match-card__reason strong {
  font-weight: 700;
}

.match-card__reason--best {
  color: var(--kiosk-gold);
}

.match-card__reason-icon {
  flex-shrink: 0;
  margin-top: 3px;
  color: var(--kiosk-amber);
}

.match-card__right {
  display: flex;
  align-items: center;
  gap: clamp(12px, 1.3vw, 20px);
  flex-shrink: 0;
}

/* 发光渐变圆环 */
.score-ring {
  position: relative;
  width: clamp(68px, 4.8vw, 80px);
  height: clamp(68px, 4.8vw, 80px);
  flex-shrink: 0;
}

.score-ring__svg {
  width: 100%;
  height: 100%;
  transform: rotate(-90deg);
  filter: drop-shadow(0 0 10px rgba(56, 189, 248, 0.42));
}

.score-ring__track {
  fill: rgba(7, 18, 44, 0.65);
  stroke: rgba(56, 189, 248, 0.16);
  stroke-width: 6;
}

.score-ring__arc {
  fill: none;
  stroke-width: 6.5;
  stroke-linecap: round;
  transition: stroke-dashoffset 0.7s var(--ease-out);
}

.score-ring__label {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
}

.score-ring__val {
  font-size: clamp(17px, 1.25vw, 21px);
  font-weight: 800;
  color: #ffffff;
  letter-spacing: -0.3px;
}

.score-ring__booth {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 16px;
  font-weight: 800;
  color: #e0f2fe;
  line-height: 1.1;
}

.score-ring__caption {
  font-size: 10.5px;
  color: var(--kiosk-text-3);
}

.match-card__detail-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-height: 46px;
  min-width: 118px;
  padding: 0 20px;
  border-radius: 999px;
  border: 1.5px solid rgba(56, 189, 248, 0.48);
  background: linear-gradient(180deg, rgba(20, 48, 108, 0.78) 0%, rgba(12, 30, 74, 0.9) 100%);
  color: #eaf5ff;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: border-color 0.2s, background 0.2s, box-shadow 0.2s, transform 0.15s;
}

.match-card__detail-btn:hover {
  border-color: var(--kiosk-cyan);
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  box-shadow: 0 0 20px rgba(34, 211, 238, 0.4);
}

.match-card__detail-btn:active {
  transform: scale(0.96);
}

@media (max-width: 780px) {
  .match-card {
    flex-wrap: wrap;
  }

  .match-card__right {
    width: 100%;
    justify-content: flex-end;
    padding-top: 6px;
    border-top: 1px solid rgba(56, 189, 248, 0.12);
  }
}
</style>
