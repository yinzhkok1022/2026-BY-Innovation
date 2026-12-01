<script setup>
import { computed, ref, useId, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { buildStructuredFloorLayout } from '../utils/floorLayout'
import {
  AI_STACK_SUB_ZONES,
  AI_STACK_ZONE,
  MAIN_ZONES,
  subZoneColor,
  zoneColor,
} from '../utils/zonePalette'

const props = defineProps({
  booths: { type: Array, default: () => [] },
  selectedId: { type: String, default: '' },
  highlightId: { type: String, default: '' },
  showSearch: { type: Boolean, default: true },
})

const emit = defineEmits(['select'])

const svgIdPrefix = useId()
const gridPatternId = `${svgIdPrefix}-expo-floor-grid`
const aiStackGradId = `${svgIdPrefix}-ai-stack-grad`
const corridorGradId = `${svgIdPrefix}-corridor-grad`

const activeZone = ref('')
const activeSubZone = ref('')
const searchText = ref('')

const layout = computed(() => buildStructuredFloorLayout(props.booths))

const corridorLandmarks = computed(() => {
  const { x, y, w, h } = layout.value.corridor
  const vw = layout.value.viewBox.width
  const inset = 18
  const leftW = 118
  const leftH = 34
  const centerW = 252
  const centerH = 38
  const rightW = 164
  const rightH = 34
  return {
    left: { x: x + inset, y: y + (h - leftH) / 2, w: leftW, h: leftH },
    center: { x: (vw - centerW) / 2, y: y + (h - centerH) / 2, w: centerW, h: centerH },
    right: { x: x + w - rightW - inset, y: y + (h - rightH) / 2, w: rightW, h: rightH },
    lineX1: x + inset + leftW + 16,
    lineX2: x + w - inset - rightW - 16,
    midY: y + h / 2,
  }
})

const normalizedQuery = computed(() => searchText.value.trim().toLowerCase())

function matchesSearch(booth) {
  const q = normalizedQuery.value
  if (!q) return true
  if ((booth.id || '').toLowerCase().includes(q)) return true
  if ((booth.name || '').toLowerCase().includes(q)) return true
  if ((booth.department || '').toLowerCase().includes(q)) return true
  if ((booth.zone || '').toLowerCase().includes(q)) return true
  if ((booth.sub_zone || '').toLowerCase().includes(q)) return true
  if (Array.isArray(booth.techs) && booth.techs.some((t) => (t.name || '').toLowerCase().includes(q))) {
    return true
  }
  if (Array.isArray(booth.experts) && booth.experts.some((e) => (e.name || '').toLowerCase().includes(q))) {
    return true
  }
  return false
}

function matchesZoneFilter(itemZone, itemSubZone = '') {
  if (!activeZone.value) return true
  if (activeZone.value !== itemZone) return false
  if (activeSubZone.value && itemSubZone !== activeSubZone.value) return false
  return true
}

function bucketForBooth(booth) {
  const bucketZone = MAIN_ZONES.includes(booth.zone) ? booth.zone : '综合'
  const bucketSub =
    bucketZone === AI_STACK_ZONE
      ? (AI_STACK_SUB_ZONES.includes(booth.sub_zone) ? booth.sub_zone : '应用')
      : ''
  return { bucketZone, bucketSub }
}

function isBoothVisible(positioned) {
  const b = positioned.booth
  const { bucketZone, bucketSub } = bucketForBooth(b)
  return matchesZoneFilter(bucketZone, bucketSub) && matchesSearch(b)
}

const matchedBooths = computed(() =>
  layout.value.booths.filter((item) => isBoothVisible(item)).map((item) => item.booth),
)

const hasActiveFilter = computed(
  () => Boolean(activeZone.value || activeSubZone.value || normalizedQuery.value),
)

const pulseId = computed(() => props.selectedId || props.highlightId || '')

function ensureBoothVisible(targetId) {
  if (!targetId || !hasActiveFilter.value) return
  const target = layout.value.booths.find((item) => item.booth.id === targetId)
  if (!target) return
  const { bucketZone, bucketSub } = bucketForBooth(target.booth)
  if (!matchesZoneFilter(bucketZone, bucketSub)) {
    activeZone.value = ''
    activeSubZone.value = ''
  }
  if (!matchesSearch(target.booth)) {
    searchText.value = ''
  }
}

watch(
  [() => props.highlightId, () => props.selectedId],
  ([newHighlight, newSelected], [oldHighlight, oldSelected] = []) => {
    if (newSelected && newSelected !== oldSelected) {
      ensureBoothVisible(newSelected)
    } else if (newHighlight && newHighlight !== oldHighlight) {
      ensureBoothVisible(newHighlight)
    }
  },
)

function toggleMainZone(zone) {
  if (activeZone.value === zone && !activeSubZone.value) {
    activeZone.value = ''
    activeSubZone.value = ''
    return
  }
  activeZone.value = zone
  activeSubZone.value = ''
}

function toggleSubZone(subZone) {
  if (activeZone.value === AI_STACK_ZONE && activeSubZone.value === subZone) {
    activeZone.value = ''
    activeSubZone.value = ''
    return
  }
  activeZone.value = AI_STACK_ZONE
  activeSubZone.value = subZone
}

function clearFilters() {
  activeZone.value = ''
  activeSubZone.value = ''
  searchText.value = ''
}

function selectBooth(booth) {
  emit('select', booth.id)
}

function onSearchEnter() {
  if (matchedBooths.value.length > 0) {
    emit('select', matchedBooths.value[0].id)
  }
}

function estimateTextEmWidth(text) {
  let units = 0
  for (const ch of text) {
    units += ch.charCodeAt(0) > 0x7f ? 1 : 0.62
  }
  return Math.max(1, units)
}

function fontSizeForCell(item) {
  const text = String(item.booth?.id || '')
  const emWidth = estimateTextEmWidth(text)
  const padX = Math.min(10, item.w * 0.16)
  const availW = Math.max(6, item.w - padX)
  const byHeight = item.h * 0.4
  const byWidth = availW / emWidth
  return Number(Math.max(6, Math.min(18, byHeight, byWidth)).toFixed(2))
}
</script>

<template>
  <div class="expo-map">
    <!-- 顶部控制栏：四大展区 + AI全栈三分类筛选 + 快速搜展台 -->
    <div class="expo-map__toolbar">
      <div class="map-legend" role="group" aria-label="展区筛选">
        <button
          type="button"
          :class="['map-legend__chip', { 'map-legend__chip--active': !activeZone }]"
          @click="activeZone = ''; activeSubZone = ''"
        >
          <span>全部</span>
          <span class="map-legend__count">{{ layout.counts.total }}</span>
        </button>

        <div class="map-legend__ai-group">
          <button
            type="button"
            :class="[
              'map-legend__chip map-legend__item',
              { 'map-legend__chip--active': activeZone === AI_STACK_ZONE && !activeSubZone },
            ]"
            @click="toggleMainZone(AI_STACK_ZONE)"
          >
            <span class="map-legend__dot" :style="{ background: zoneColor(booths, AI_STACK_ZONE) }" />
            <span>{{ AI_STACK_ZONE }}</span>
            <span class="map-legend__count">{{ layout.counts.zones[AI_STACK_ZONE] }}</span>
          </button>

          <button
            v-for="sub in AI_STACK_SUB_ZONES"
            :key="sub"
            type="button"
            :class="[
              'map-legend__subchip',
              { 'map-legend__subchip--active': activeZone === AI_STACK_ZONE && activeSubZone === sub },
            ]"
            @click="toggleSubZone(sub)"
          >
            <span class="map-legend__dot map-legend__dot--sm" :style="{ background: subZoneColor(sub) }" />
            <span>{{ sub }}</span>
            <span class="map-legend__count">{{ layout.counts.subZones[sub] }}</span>
          </button>
        </div>

        <button
          v-for="zone in ['安全', '生态', '综合']"
          :key="zone"
          type="button"
          :class="[
            'map-legend__chip map-legend__item',
            { 'map-legend__chip--active': activeZone === zone },
          ]"
          @click="toggleMainZone(zone)"
        >
          <span class="map-legend__dot" :style="{ background: zoneColor(booths, zone) }" />
          <span>{{ zone }}</span>
          <span class="map-legend__count">{{ layout.counts.zones[zone] }}</span>
        </button>
      </div>

      <div v-if="showSearch" class="expo-map__search">
        <AppIcon name="search" :size="16" class="expo-map__search-icon" />
        <input
          v-model="searchText"
          type="text"
          class="expo-map__search-input"
          placeholder="搜展台号、部门或技术…"
          aria-label="搜索展台"
          data-testid="map-search-input"
          @keydown.enter.prevent="onSearchEnter"
        />
        <span v-if="normalizedQuery" class="expo-map__search-badge">
          {{ matchedBooths.length }} 命中
        </span>
        <button
          v-if="hasActiveFilter"
          type="button"
          class="expo-map__clear"
          aria-label="重置筛选"
          @click="clearFilters"
        >
          <AppIcon name="close" :size="14" />
        </button>
      </div>
    </div>

    <!-- 结构化展馆 SVG 平面图 -->
    <div class="expo-map__frame">
      <svg
        :viewBox="`0 0 ${layout.viewBox.width} ${layout.viewBox.height}`"
        class="expo-map__svg"
        role="img"
        aria-label="展馆平面图"
      >
        <defs>
          <pattern :id="gridPatternId" width="24" height="24" patternUnits="userSpaceOnUse">
            <path d="M 24 0 L 0 0 0 24" fill="none" stroke="rgba(56,189,248,0.10)" stroke-width="0.8" />
          </pattern>
          <linearGradient :id="aiStackGradId" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="rgba(76, 111, 255, 0.14)" />
            <stop offset="100%" stop-color="rgba(139, 92, 246, 0.10)" />
          </linearGradient>
          <linearGradient :id="corridorGradId" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stop-color="rgba(14, 165, 233, 0.10)" />
            <stop offset="50%" stop-color="rgba(56, 189, 248, 0.18)" />
            <stop offset="100%" stop-color="rgba(14, 165, 233, 0.10)" />
          </linearGradient>
        </defs>

        <!-- 展馆地板底图 -->
        <rect x="0" y="0" :width="layout.viewBox.width" :height="layout.viewBox.height" rx="18" fill="#071330" />
        <rect x="0" y="0" :width="layout.viewBox.width" :height="layout.viewBox.height" rx="18" :fill="`url(#${gridPatternId})`" />

        <!-- 上半区：AI全栈大区外框 -->
        <g :opacity="!activeZone || activeZone === AI_STACK_ZONE ? 1 : 0.42" class="expo-zone-group">
          <rect
            :x="layout.aiStackBox.x"
            :y="layout.aiStackBox.y"
            :width="layout.aiStackBox.w"
            :height="layout.aiStackBox.h"
            rx="16"
            :fill="`url(#${aiStackGradId})`"
            stroke="rgba(96, 165, 250, 0.42)"
            stroke-width="1.6"
          />
          <circle
            :cx="layout.aiStackBox.x + 22"
            :cy="layout.aiStackBox.y + 22"
            r="5.5"
            :fill="layout.aiStackBox.color"
          />
          <text
            :x="layout.aiStackBox.x + 35"
            :y="layout.aiStackBox.y + 27.5"
            font-size="16"
            font-weight="800"
            fill="#ffffff"
          >
            {{ layout.aiStackBox.title }} · 核心展区
          </text>
          <rect
            :x="layout.aiStackBox.x + layout.aiStackBox.w - 102"
            :y="layout.aiStackBox.y + 10"
            width="86"
            height="24"
            rx="12"
            fill="rgba(76, 111, 255, 0.25)"
            stroke="rgba(147, 197, 253, 0.35)"
            stroke-width="1"
          />
          <text
            :x="layout.aiStackBox.x + layout.aiStackBox.w - 59"
            :y="layout.aiStackBox.y + 26"
            text-anchor="middle"
            font-size="12.5"
            font-weight="700"
            fill="#bfdbfe"
          >
            {{ layout.aiStackBox.count }} 展台
          </text>
        </g>

        <!-- AI全栈内嵌 3 个子区岛 -->
        <g
          v-for="island in layout.subZones"
          :key="island.key"
          class="expo-island"
          :opacity="matchesZoneFilter(island.zone, island.subZone) ? 1 : 0.32"
        >
          <rect
            :x="island.box.x"
            :y="island.box.y"
            :width="island.box.w"
            :height="island.box.h"
            rx="12"
            fill="rgba(9, 22, 54, 0.78)"
            :stroke="island.color"
            stroke-opacity="0.45"
            stroke-width="1.3"
          />
          <rect
            :x="island.box.x"
            :y="island.box.y"
            :width="island.box.w"
            height="34"
            rx="12"
            :fill="island.color"
            fill-opacity="0.14"
          />
          <circle
            :cx="island.box.x + 16"
            :cy="island.box.y + 18"
            r="4.5"
            :fill="island.color"
          />
          <text
            :x="island.box.x + 27"
            :y="island.box.y + 22.5"
            font-size="14"
            font-weight="700"
            fill="#f1f5f9"
          >
            {{ island.title }}
          </text>
          <text
            :x="island.box.x + island.box.w - 14"
            :y="island.box.y + 22"
            text-anchor="end"
            font-size="12"
            font-weight="600"
            fill="#93c5fd"
          >
            {{ island.count }} 展台
          </text>
        </g>

        <!-- 中庭主通道与场馆地标 -->
        <g class="expo-corridor">
          <rect
            :x="layout.corridor.x"
            :y="layout.corridor.y"
            :width="layout.corridor.w"
            :height="layout.corridor.h"
            rx="12"
            :fill="`url(#${corridorGradId})`"
            stroke="rgba(56, 189, 248, 0.30)"
            stroke-width="1.2"
            stroke-dasharray="6 4"
          />
          <line
            :x1="corridorLandmarks.lineX1"
            :y1="corridorLandmarks.midY"
            :x2="corridorLandmarks.lineX2"
            :y2="corridorLandmarks.midY"
            stroke="rgba(125, 211, 252, 0.25)"
            stroke-width="1.6"
            stroke-dasharray="10 8"
          />

          <!-- 左地标：主入口 -->
          <g :transform="`translate(${corridorLandmarks.left.x}, ${corridorLandmarks.left.y})`">
            <rect
              :width="corridorLandmarks.left.w"
              :height="corridorLandmarks.left.h"
              rx="17"
              fill="rgba(16, 185, 129, 0.22)"
              stroke="#34d399"
              stroke-width="1.2"
            />
            <path d="M18 17 L28 17 M24 12 L29 17 L24 22" fill="none" stroke="#6ee7b7" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
            <text x="68" y="21.5" text-anchor="middle" font-size="13.5" font-weight="700" fill="#a7f3d0">
              主入口
            </text>
          </g>

          <!-- 中地标：AI 导览机（您在这里） -->
          <g :transform="`translate(${corridorLandmarks.center.x}, ${corridorLandmarks.center.y})`">
            <rect
              :width="corridorLandmarks.center.w"
              :height="corridorLandmarks.center.h"
              rx="19"
              fill="rgba(8, 145, 178, 0.34)"
              stroke="#22d3ee"
              stroke-width="1.5"
            />
            <circle cx="24" cy="19" r="6" fill="#22d3ee" class="expo-kiosk-dot" />
            <circle cx="24" cy="19" r="3" fill="#ffffff" />
            <text x="138" y="24" text-anchor="middle" font-size="14" font-weight="800" fill="#ecfeff">
              AI 导览机（您在这里）
            </text>
          </g>

          <!-- 右地标：主通道指引 -->
          <g :transform="`translate(${corridorLandmarks.right.x}, ${corridorLandmarks.right.y})`">
            <rect
              :width="corridorLandmarks.right.w"
              :height="corridorLandmarks.right.h"
              rx="17"
              fill="rgba(15, 34, 78, 0.78)"
              stroke="rgba(147, 197, 253, 0.42)"
              stroke-width="1.1"
            />
            <text x="74" y="21.5" text-anchor="middle" font-size="13" font-weight="600" fill="#bae6fd">
              主通道指引
            </text>
            <path d="M128 17 L142 17 M137 12 L143 17 L137 22" fill="none" stroke="#7dd3fc" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
          </g>
        </g>

        <!-- 下半区：安全 / 生态 / 综合 三大展区岛 -->
        <g
          v-for="island in layout.bottomZones"
          :key="island.key"
          class="expo-island"
          :opacity="matchesZoneFilter(island.zone) ? 1 : 0.32"
        >
          <rect
            :x="island.box.x"
            :y="island.box.y"
            :width="island.box.w"
            :height="island.box.h"
            rx="14"
            fill="rgba(10, 24, 58, 0.84)"
            :stroke="island.color"
            stroke-opacity="0.55"
            stroke-width="1.5"
          />
          <rect
            :x="island.box.x"
            :y="island.box.y"
            :width="island.box.w"
            height="36"
            rx="14"
            :fill="island.color"
            fill-opacity="0.16"
          />
          <circle
            :cx="island.box.x + 18"
            :cy="island.box.y + 18"
            r="5"
            :fill="island.color"
          />
          <text
            :x="island.box.x + 30"
            :y="island.box.y + 23"
            font-size="15.5"
            font-weight="800"
            fill="#ffffff"
          >
            {{ island.title }}展区
          </text>
          <text
            :x="island.box.x + island.box.w - 16"
            :y="island.box.y + 22.5"
            text-anchor="end"
            font-size="12.5"
            font-weight="700"
            fill="#cbd5e1"
          >
            {{ island.count }} 展台
          </text>
        </g>

        <!-- 50 个展台节点 -->
        <g
          v-for="item in layout.booths"
          :key="item.booth.id"
          class="map-booth kiosk-map-booth"
          :class="{
            'map-booth--active kiosk-map-booth--active': item.booth.id === selectedId,
            'map-booth--pulse': item.booth.id === pulseId && isBoothVisible(item),
            'map-booth--matched': normalizedQuery && isBoothVisible(item),
            'map-booth--dimmed': hasActiveFilter && !isBoothVisible(item),
          }"
          role="button"
          tabindex="0"
          :aria-label="`展台 ${item.booth.id} ${item.booth.name}`"
          @click="selectBooth(item.booth)"
          @keydown.enter.prevent="selectBooth(item.booth)"
          @keydown.space.prevent="selectBooth(item.booth)"
        >
          <title>{{ item.booth.id }} · {{ item.booth.name }}（{{ item.booth.department }}）</title>

          <!-- 定位脉冲光环（仅对未淡出的命中/可见展台显示） -->
          <rect
            v-if="item.booth.id === pulseId && isBoothVisible(item)"
            :x="item.x - 4"
            :y="item.y - 4"
            :width="item.w + 8"
            :height="item.h + 8"
            rx="11"
            fill="none"
            stroke="#38bdf8"
            stroke-width="2.4"
            class="expo-booth-pulse"
          />

          <rect
            :x="item.x"
            :y="item.y"
            :width="item.w"
            :height="item.h"
            rx="8"
            :fill="item.color"
            :fill-opacity="item.booth.id === selectedId ? 0.94 : 0.34"
            :stroke="item.booth.id === selectedId ? '#ffffff' : (normalizedQuery && isBoothVisible(item) ? '#38bdf8' : item.color)"
            :stroke-width="item.booth.id === selectedId ? 2.4 : (normalizedQuery && isBoothVisible(item) ? 2 : 1.3)"
          />
          <text
            :x="item.x + item.w / 2"
            :y="item.y + item.h / 2 + fontSizeForCell(item) * 0.35"
            text-anchor="middle"
            :font-size="fontSizeForCell(item)"
            font-weight="800"
            fill="#ffffff"
          >
            {{ item.booth.id }}
          </text>
        </g>

        <!-- 底部展馆标语 -->
        <text
          :x="layout.viewBox.width / 2"
          :y="layout.viewBox.height - 9"
          text-anchor="middle"
          font-size="12.5"
          font-weight="500"
          fill="#7da0d6"
          letter-spacing="1.6"
        >
          2026年北研创新技术展 · 展馆智能导览平面图
        </text>
      </svg>

      <div v-if="hasActiveFilter && matchedBooths.length === 0" class="expo-map__empty" role="status">
        <div class="expo-map__empty-card">
          <p class="expo-map__empty-title">
            {{ normalizedQuery ? `未找到与「${searchText.trim()}」匹配的展台` : '当前筛选展区暂无展台' }}
          </p>
          <p class="expo-map__empty-desc">可尝试更换关键词，或一键重置筛选查看全部展台</p>
          <button type="button" class="expo-map__empty-reset" @click="clearFilters">
            重置筛选
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.expo-map {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.expo-map__toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 14px;
}

.map-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.map-legend__ai-group {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  padding: 3px 6px;
  border-radius: 999px;
  background: rgba(15, 34, 78, 0.56);
  border: 1px solid rgba(76, 111, 255, 0.28);
}

.map-legend__chip,
.map-legend__subchip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 32px;
  padding: 4px 12px;
  border-radius: 999px;
  background: rgba(12, 29, 68, 0.78);
  border: 1px solid rgba(56, 189, 248, 0.24);
  font-size: 13px;
  font-weight: 600;
  color: var(--kiosk-text-2);
  cursor: pointer;
  transition: background 0.18s, border-color 0.18s, color 0.18s;
}

.map-legend__subchip {
  min-height: 28px;
  padding: 2px 10px;
  font-size: 12.5px;
  background: rgba(9, 21, 52, 0.72);
  border-color: rgba(96, 165, 250, 0.2);
}

.map-legend__chip:hover,
.map-legend__subchip:hover {
  border-color: rgba(56, 189, 248, 0.65);
  color: #ffffff;
}

.map-legend__chip--active,
.map-legend__subchip--active {
  background: rgba(37, 99, 235, 0.42);
  border-color: #38bdf8;
  color: #ffffff;
  box-shadow: 0 0 12px rgba(56, 189, 248, 0.28);
}

.map-legend__dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  display: inline-block;
  flex-shrink: 0;
}

.map-legend__dot--sm {
  width: 7px;
  height: 7px;
}

.map-legend__count {
  font-size: 11.5px;
  font-weight: 700;
  color: #93c5fd;
  opacity: 0.9;
}

.expo-map__search {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 240px;
  max-width: 320px;
  flex: 1;
  padding: 0 12px;
  height: 36px;
  border-radius: 999px;
  background: rgba(8, 20, 50, 0.85);
  border: 1px solid rgba(56, 189, 248, 0.3);
}

.expo-map__search:focus-within {
  border-color: #38bdf8;
  box-shadow: 0 0 0 2px rgba(56, 189, 248, 0.18);
}

.expo-map__search-icon {
  color: #7dd3fc;
  flex-shrink: 0;
}

.expo-map__search-input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  color: #f1f5f9;
  font-size: 13px;
}

.expo-map__search-input::placeholder {
  color: #7da0d6;
}

.expo-map__search-badge {
  font-size: 11.5px;
  font-weight: 700;
  color: #67e8f9;
  white-space: nowrap;
}

.expo-map__clear {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: none;
  background: rgba(56, 189, 248, 0.18);
  color: #e2e8f0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}

.expo-map__clear:hover {
  background: rgba(56, 189, 248, 0.35);
}

.expo-map__frame {
  position: relative;
  border-radius: 14px;
  overflow: hidden;
  border: 1px solid rgba(56, 189, 248, 0.22);
  background: #071330;
}

.expo-map__empty {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background: rgba(5, 13, 34, 0.58);
  backdrop-filter: blur(4px);
}

.expo-map__empty-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 22px 28px;
  border-radius: 16px;
  background: rgba(11, 26, 62, 0.94);
  border: 1px solid rgba(56, 189, 248, 0.36);
  box-shadow: 0 16px 36px rgba(2, 6, 23, 0.55);
  text-align: center;
}

.expo-map__empty-title {
  font-size: 15.5px;
  font-weight: 700;
  color: #ffffff;
}

.expo-map__empty-desc {
  font-size: 13px;
  color: #93c5fd;
}

.expo-map__empty-reset {
  margin-top: 6px;
  min-height: 36px;
  padding: 0 20px;
  border: none;
  border-radius: 999px;
  background: var(--kiosk-grad-cta, linear-gradient(135deg, #06b6d4 0%, #3b82f6 100%));
  color: #ffffff;
  font-size: 13.5px;
  font-weight: 700;
  cursor: pointer;
}

.expo-map__empty-reset:hover {
  filter: brightness(1.08);
}

.expo-map__svg {
  width: 100%;
  height: auto;
  display: block;
}

.expo-zone-group,
.expo-island {
  transition: opacity 0.2s var(--ease-out, ease);
}

.map-booth {
  cursor: pointer;
  transition: opacity 0.2s var(--ease-out, ease);
}

.map-booth rect {
  transition: fill-opacity 0.2s, stroke-width 0.2s, stroke 0.2s;
}

.map-booth:hover rect {
  fill-opacity: 0.78;
}

.map-booth--dimmed {
  opacity: 0.2;
}

.expo-booth-pulse {
  transform-box: fill-box;
  transform-origin: center;
  animation: expoBoothPulse 1.8s cubic-bezier(0, 0, 0.2, 1) infinite;
}

.expo-kiosk-dot {
  transform-box: fill-box;
  transform-origin: center;
  animation: expoKioskPing 2.2s ease-out infinite;
}

@keyframes expoBoothPulse {
  0% {
    transform: scale(0.98);
    opacity: 0.95;
  }
  70% {
    transform: scale(1.16);
    opacity: 0;
  }
  100% {
    transform: scale(1.16);
    opacity: 0;
  }
}

@keyframes expoKioskPing {
  0% {
    transform: scale(0.85);
    opacity: 0.9;
  }
  70% {
    transform: scale(1.7);
    opacity: 0.15;
  }
  100% {
    transform: scale(1.7);
    opacity: 0.15;
  }
}

@media (prefers-reduced-motion: reduce) {
  .expo-booth-pulse,
  .expo-kiosk-dot {
    animation: none;
  }
}
</style>
