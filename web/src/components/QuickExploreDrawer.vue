<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { domainVisual } from '../utils/matchQuery'
import { zonesFrom, zoneColor as paletteZoneColor } from '../utils/zonePalette'

const props = defineProps({
  open: { type: Boolean, default: false },
  initialTab: { type: String, default: 'all' }, // 'all' | 'map'
  initialBoothId: { type: String, default: '' },
  techs: { type: Array, default: () => [] },
  booths: { type: Array, default: () => [] },
})

const emit = defineEmits(['close', 'select-tech'])

const activeTab = ref('all')
const selectedDepartment = ref('')
const selectedBoothId = ref('')

watch(
  () => [props.open, props.initialTab, props.initialBoothId],
  ([isOpen, tab, boothId]) => {
    if (!isOpen) return
    activeTab.value = tab === 'map' ? 'map' : 'all'
    if (boothId && props.booths.some((b) => b.id === boothId)) {
      selectedBoothId.value = boothId
    } else if (!selectedBoothId.value && props.booths.length) {
      selectedBoothId.value = props.booths[0].id
    }
  },
  { immediate: true },
)

function onKeydown(event) {
  if (event.key === 'Escape' && props.open) emit('close')
}

watch(
  () => props.open,
  (isOpen) => {
    if (typeof window === 'undefined') return
    if (isOpen) window.addEventListener('keydown', onKeydown)
    else window.removeEventListener('keydown', onKeydown)
  },
  { immediate: true },
)

onUnmounted(() => {
  if (typeof window !== 'undefined') window.removeEventListener('keydown', onKeydown)
})

const departments = computed(() => [...new Set(props.techs.map((t) => t.department))])
const filteredTechs = computed(() =>
  props.techs.filter((t) => !selectedDepartment.value || t.department === selectedDepartment.value),
)

const validBooths = computed(() =>
  props.booths.filter((b) => [b.x, b.y, b.w, b.h].every((v) => Number.isFinite(v))),
)
const zones = computed(() => zonesFrom(validBooths.value))
const selectedBooth = computed(() => props.booths.find((b) => b.id === selectedBoothId.value) || null)

function zoneColor(zone) {
  return paletteZoneColor(validBooths.value, zone)
}
</script>

<template>
  <transition name="explore-fade">
    <div
      v-if="open"
      class="explore-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="展馆速览"
      data-testid="quick-explore-drawer"
      @click.self="emit('close')"
    >
      <div class="explore-sheet kiosk-glass">
        <header class="explore-sheet__head">
          <div class="explore-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              :aria-selected="activeTab === 'all'"
              :class="['explore-tab', { 'explore-tab--active': activeTab === 'all' }]"
              @click="activeTab = 'all'"
            >
              <AppIcon name="grid" :size="18" />
              <span>全部技术成果（{{ techs.length }}）</span>
            </button>
            <button
              type="button"
              role="tab"
              :aria-selected="activeTab === 'map'"
              :class="['explore-tab', { 'explore-tab--active': activeTab === 'map' }]"
              @click="activeTab = 'map'"
            >
              <AppIcon name="map" :size="18" />
              <span>展馆展台图（{{ booths.length }}）</span>
            </button>
          </div>

          <button
            type="button"
            class="explore-close"
            aria-label="关闭展馆速览"
            @click="emit('close')"
          >
            <AppIcon name="close" :size="22" />
          </button>
        </header>

        <!-- Tab 1: 全部技术成果速览 -->
        <div v-if="activeTab === 'all'" class="explore-body kiosk-scroll">
          <div class="dept-pills">
            <button
              type="button"
              :class="['dept-pill', { 'dept-pill--on': !selectedDepartment }]"
              @click="selectedDepartment = ''"
            >
              全部部门
            </button>
            <button
              v-for="dept in departments"
              :key="dept"
              type="button"
              :class="['dept-pill', { 'dept-pill--on': selectedDepartment === dept }]"
              @click="selectedDepartment = dept"
            >
              {{ dept }}
            </button>
          </div>

          <div class="explore-grid">
            <article
              v-for="tech in filteredTechs"
              :key="tech.id"
              class="mini-tech-card"
              role="button"
              tabindex="0"
              @click="emit('select-tech', tech.id)"
              @keydown.enter.prevent="emit('select-tech', tech.id)"
            >
              <div
                class="mini-tech-card__icon"
                :style="{ background: domainVisual(tech.field, tech.tags, tech.department).gradient }"
              >
                <AppIcon :name="domainVisual(tech.field, tech.tags, tech.department).icon" :size="24" />
              </div>
              <div class="mini-tech-card__info">
                <div class="mini-tech-card__top">
                  <h4>{{ tech.name }}</h4>
                  <span class="mini-tech-card__booth">{{ tech.booth_id }}</span>
                </div>
                <p>{{ tech.summary }}</p>
                <div class="mini-tech-card__foot">
                  <span class="mini-tech-card__dept">{{ tech.department }}</span>
                  <span v-for="tag in (tech.tags || []).slice(0, 2)" :key="tag" class="kiosk-tag">{{ tag }}</span>
                </div>
              </div>
            </article>
          </div>
        </div>

        <!-- Tab 2: 展馆展台平面图 -->
        <div v-else class="explore-body explore-body--map kiosk-scroll">
          <div class="map-legend">
            <span v-for="item in zones" :key="item.zone" class="map-legend__item">
              <span class="map-legend__dot" :style="{ background: item.color }" />
              {{ item.zone }}
            </span>
          </div>

          <div class="explore-map-layout">
            <div class="explore-map-canvas">
              <svg viewBox="0 0 100 60" class="explore-map-svg" role="img" aria-label="展馆平面图">
                <defs>
                  <pattern id="kioskFloorGrid" width="5" height="5" patternUnits="userSpaceOnUse">
                    <path d="M 5 0 L 0 0 0 5" fill="none" stroke="rgba(56,189,248,0.16)" stroke-width="0.24" />
                  </pattern>
                </defs>
                <rect x="0" y="0" width="100" height="60" rx="3" fill="#071330" />
                <rect x="0" y="0" width="100" height="60" rx="3" fill="url(#kioskFloorGrid)" />
                <text x="50" y="57.2" text-anchor="middle" font-size="2.2" fill="#7da0d6" letter-spacing="0.5">
                  2026年北研创新技术展 · 展馆展台分布图（点击任意展台查看）
                </text>
                <g
                  v-for="booth in validBooths"
                  :key="booth.id"
                  class="kiosk-map-booth"
                  :class="{ 'kiosk-map-booth--active': booth.id === selectedBoothId }"
                  role="button"
                  tabindex="0"
                  :aria-label="`展台 ${booth.id} ${booth.name}`"
                  @click="selectedBoothId = booth.id"
                  @keydown.enter.prevent="selectedBoothId = booth.id"
                >
                  <rect
                    :x="booth.x"
                    :y="booth.y"
                    :width="booth.w"
                    :height="booth.h"
                    rx="1.8"
                    :fill="zoneColor(booth.zone)"
                    :opacity="booth.id === selectedBoothId ? 0.96 : 0.36"
                    :stroke="booth.id === selectedBoothId ? '#ffffff' : zoneColor(booth.zone)"
                    :stroke-width="booth.id === selectedBoothId ? 0.85 : 0.45"
                  />
                  <text
                    :x="booth.x + booth.w / 2"
                    :y="booth.y + booth.h / 2 + 1"
                    text-anchor="middle"
                    font-size="2.7"
                    font-weight="800"
                    fill="#ffffff"
                  >{{ booth.id }}</text>
                </g>
              </svg>
            </div>

            <aside v-if="selectedBooth" class="explore-booth-detail">
              <div class="explore-booth-detail__head">
                <span class="explore-booth-detail__badge" :style="{ background: zoneColor(selectedBooth.zone) }">
                  {{ selectedBooth.id }}
                </span>
                <span class="explore-booth-detail__zone">{{ selectedBooth.zone }}</span>
              </div>
              <h3>{{ selectedBooth.name }}</h3>
              <p class="explore-booth-detail__loc">{{ selectedBooth.location }} · {{ selectedBooth.department }}</p>
              <p class="explore-booth-detail__intro">{{ selectedBooth.intro }}</p>

              <h4>本展台成果（{{ (selectedBooth.techs || []).length }}）</h4>
              <div class="explore-booth-techs">
                <button
                  v-for="t in selectedBooth.techs || []"
                  :key="t.id"
                  type="button"
                  class="explore-booth-tech-btn"
                  @click="emit('select-tech', t.id)"
                >
                  <span>{{ t.name }}</span>
                  <AppIcon name="chevron-right" :size="16" />
                </button>
              </div>

              <h4 v-if="(selectedBooth.experts || []).length">在场专家</h4>
              <ul v-if="(selectedBooth.experts || []).length" class="explore-booth-experts">
                <li v-for="e in selectedBooth.experts" :key="e.id">
                  <strong>{{ e.name }}</strong>
                  <span>{{ e.title }}</span>
                </li>
              </ul>
            </aside>
          </div>
        </div>
      </div>
    </div>
  </transition>
</template>

<style scoped>
.explore-backdrop {
  position: fixed;
  inset: 0;
  z-index: 55;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background: rgba(2, 6, 20, 0.76);
  backdrop-filter: blur(8px);
}

.explore-sheet {
  width: min(1320px, 95vw);
  height: min(860px, 90dvh);
  background: linear-gradient(180deg, rgba(8, 20, 50, 0.96) 0%, rgba(5, 13, 34, 0.98) 100%);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.explore-sheet__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 24px;
  border-bottom: 1px solid rgba(56, 189, 248, 0.18);
  flex-shrink: 0;
}

.explore-tabs {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.explore-tab {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 48px;
  padding: 0 22px;
  border-radius: 999px;
  border: 1px solid rgba(96, 165, 250, 0.28);
  background: rgba(15, 34, 78, 0.72);
  color: var(--kiosk-text-2);
  font-size: 15.5px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.explore-tab--active {
  border-color: var(--kiosk-cyan);
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  box-shadow: 0 6px 20px rgba(37, 99, 235, 0.42);
}

.explore-close {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  border: 1px solid rgba(56, 189, 248, 0.34);
  background: rgba(18, 40, 88, 0.78);
  color: #e6f2ff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.explore-body {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px 28px;
}

.dept-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 18px;
}

.dept-pill {
  min-height: 42px;
  padding: 0 18px;
  border-radius: 999px;
  border: 1px solid rgba(96, 165, 250, 0.26);
  background: rgba(13, 30, 68, 0.72);
  color: var(--kiosk-text-2);
  font-size: 14.5px;
  font-weight: 500;
  cursor: pointer;
}

.dept-pill--on {
  border-color: var(--kiosk-cyan);
  background: rgba(14, 165, 233, 0.28);
  color: #ffffff;
  font-weight: 700;
}

.explore-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
  gap: 14px;
}

.mini-tech-card {
  display: flex;
  gap: 14px;
  padding: 16px;
  border-radius: 16px;
  background: rgba(13, 30, 68, 0.72);
  border: 1px solid rgba(56, 189, 248, 0.22);
  cursor: pointer;
  transition: border-color 0.2s, transform 0.16s, background 0.2s;
}

.mini-tech-card:hover {
  border-color: var(--kiosk-cyan);
  background: rgba(20, 44, 96, 0.85);
  transform: translateY(-2px);
}

.mini-tech-card__icon {
  width: 52px;
  height: 52px;
  border-radius: 14px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #ffffff;
  flex-shrink: 0;
}

.mini-tech-card__info {
  flex: 1;
  min-width: 0;
}

.mini-tech-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}

.mini-tech-card__top h4 {
  font-size: 16.5px;
  font-weight: 700;
  color: #ffffff;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mini-tech-card__booth {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12.5px;
  font-weight: 700;
  color: var(--kiosk-cyan);
  padding: 2px 8px;
  border-radius: 6px;
  background: rgba(8, 145, 178, 0.24);
  flex-shrink: 0;
}

.mini-tech-card__info p {
  font-size: 13.5px;
  line-height: 1.5;
  color: var(--kiosk-text-3);
  margin-bottom: 10px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.mini-tech-card__foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.mini-tech-card__dept {
  font-size: 12.5px;
  color: #93c5fd;
  margin-right: 4px;
}

/* 地图标签页 */
.map-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 16px;
}

.map-legend__item {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 5px 14px;
  border-radius: 999px;
  background: rgba(13, 30, 68, 0.78);
  border: 1px solid rgba(56, 189, 248, 0.22);
  font-size: 13.5px;
  color: var(--kiosk-text-2);
}

.map-legend__dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.explore-map-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(300px, 0.85fr);
  gap: 20px;
  align-items: start;
}

.explore-map-canvas {
  padding: 14px;
  border-radius: 18px;
  background: rgba(9, 22, 54, 0.78);
  border: 1px solid rgba(56, 189, 248, 0.24);
}

.explore-map-svg {
  width: 100%;
  height: auto;
  display: block;
  border-radius: 12px;
}

.kiosk-map-booth {
  cursor: pointer;
}

.kiosk-map-booth rect {
  transition: opacity 0.2s, stroke-width 0.2s;
}

.kiosk-map-booth:hover rect {
  opacity: 0.78;
}

.explore-booth-detail {
  padding: 20px;
  border-radius: 18px;
  background: rgba(12, 28, 66, 0.82);
  border: 1px solid rgba(56, 189, 248, 0.28);
}

.explore-booth-detail__head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}

.explore-booth-detail__badge {
  padding: 4px 12px;
  border-radius: 8px;
  color: #ffffff;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 14px;
  font-weight: 800;
}

.explore-booth-detail__zone {
  font-size: 13px;
  color: var(--kiosk-text-2);
}

.explore-booth-detail h3 {
  font-size: 20px;
  font-weight: 800;
  color: #ffffff;
  margin-bottom: 4px;
}

.explore-booth-detail__loc {
  font-size: 13.5px;
  color: #93c5fd;
  margin-bottom: 10px;
}

.explore-booth-detail__intro {
  font-size: 14px;
  line-height: 1.6;
  color: var(--kiosk-text-3);
  margin-bottom: 16px;
}

.explore-booth-detail h4 {
  font-size: 14.5px;
  font-weight: 700;
  color: #ffffff;
  margin: 14px 0 8px;
}

.explore-booth-techs {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.explore-booth-tech-btn {
  min-height: 46px;
  padding: 0 14px;
  border-radius: 12px;
  border: 1px solid rgba(56, 189, 248, 0.28);
  background: rgba(18, 42, 94, 0.72);
  color: #eaf4ff;
  font-size: 14.5px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: space-between;
  cursor: pointer;
}

.explore-booth-tech-btn:hover {
  border-color: var(--kiosk-cyan);
  background: var(--kiosk-grad-cta);
}

.explore-booth-experts {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.explore-booth-experts li {
  display: flex;
  justify-content: space-between;
  padding: 10px 14px;
  border-radius: 10px;
  background: rgba(7, 18, 44, 0.7);
  font-size: 14px;
  color: var(--kiosk-text-2);
}

.explore-booth-experts strong {
  color: #ffffff;
}

.explore-fade-enter-active,
.explore-fade-leave-active {
  transition: opacity 0.22s var(--ease-out);
}

.explore-fade-enter-from,
.explore-fade-leave-to {
  opacity: 0;
}

@media (max-width: 960px) {
  .explore-map-layout {
    grid-template-columns: 1fr;
  }

  .explore-grid {
    grid-template-columns: 1fr;
  }
}
</style>
