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
const stageGradId = `${svgIdPrefix}-stage-grad`
const teaGradId = `${svgIdPrefix}-tea-grad`
const checkinGradId = `${svgIdPrefix}-checkin-grad`

const activeZone = ref('')
const activeSubZone = ref('')
const searchText = ref('')

const layout = computed(() => buildStructuredFloorLayout(props.booths))

const audienceSeats = computed(() => {
  const { rows, cols, startX, startY, seatW, seatH, gapX, gapY } = layout.value.landmarks.audience
  const seats = []
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      seats.push({
        key: `${r}-${c}`,
        x: startX + c * (seatW + gapX),
        y: startY + r * (seatH + gapY),
        w: seatW,
        h: seatH,
      })
    }
  }
  return seats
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
  const byHeight = item.h * 0.42
  const byWidth = availW / emWidth
  return Number(Math.max(6, Math.min(14.5, byHeight, byWidth)).toFixed(2))
}

function verticalChars(text) {
  return Array.from(String(text || ''))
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

    <!-- 实际场地布局 SVG 平面图 -->
    <div class="expo-map__frame">
      <svg
        :viewBox="`0 0 ${layout.viewBox.width} ${layout.viewBox.height}`"
        class="expo-map__svg"
        role="img"
        aria-label="展馆平面图"
      >
        <defs>
          <pattern :id="gridPatternId" width="24" height="24" patternUnits="userSpaceOnUse">
            <path d="M 24 0 L 0 0 0 24" fill="none" stroke="rgba(56,189,248,0.08)" stroke-width="0.8" />
          </pattern>
          <linearGradient :id="stageGradId" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stop-color="#1e40af" stop-opacity="0.82" />
            <stop offset="50%" stop-color="#2563eb" stop-opacity="0.92" />
            <stop offset="100%" stop-color="#1e40af" stop-opacity="0.82" />
          </linearGradient>
          <linearGradient :id="teaGradId" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stop-color="rgba(139, 92, 246, 0.28)" />
            <stop offset="50%" stop-color="rgba(167, 139, 250, 0.36)" />
            <stop offset="100%" stop-color="rgba(139, 92, 246, 0.28)" />
          </linearGradient>
          <linearGradient :id="checkinGradId" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="rgba(14, 165, 233, 0.24)" />
            <stop offset="100%" stop-color="rgba(56, 189, 248, 0.16)" />
          </linearGradient>
        </defs>

        <!-- 展馆地板底图 -->
        <rect x="0" y="0" :width="layout.viewBox.width" :height="layout.viewBox.height" rx="18" fill="#071330" />
        <rect x="0" y="0" :width="layout.viewBox.width" :height="layout.viewBox.height" rx="18" :fill="`url(#${gridPatternId})`" />

        <!-- 主展厅建筑轮廓与结构柱井 -->
        <g class="venue-architecture">
          <!-- 主展厅室内地坪 -->
          <rect
            :x="layout.landmarks.hall.x"
            :y="layout.landmarks.hall.y"
            :width="layout.landmarks.hall.w"
            :height="layout.landmarks.hall.h"
            fill="rgba(10, 25, 60, 0.52)"
            stroke="rgba(59, 130, 246, 0.45)"
            stroke-width="1.6"
          />

          <!-- 北侧建筑墙体与双开门（左上、右上） -->
          <rect x="52" y="42" width="88" height="20" fill="rgba(30, 58, 138, 0.35)" stroke="#3b82f6" stroke-width="1.5" />
          <path d="M144 52 A28 28 0 0 1 172 24 L172 52 M200 52 A28 28 0 0 0 172 24" fill="none" stroke="rgba(148, 163, 184, 0.55)" stroke-width="1.3" />
          <rect x="204" y="42" width="714" height="16" fill="rgba(30, 58, 138, 0.35)" stroke="#3b82f6" stroke-width="1.5" />
          <!-- 舞台正后方双建筑柱体 -->
          <rect x="518" y="42" width="44" height="22" fill="rgba(100, 116, 139, 0.42)" stroke="rgba(148, 163, 184, 0.45)" stroke-width="1" />
          <rect x="582" y="42" width="44" height="22" fill="rgba(100, 116, 139, 0.42)" stroke="rgba(148, 163, 184, 0.45)" stroke-width="1" />
          <path d="M922 52 A28 28 0 0 1 950 24 L950 52 M978 52 A28 28 0 0 0 950 24" fill="none" stroke="rgba(148, 163, 184, 0.55)" stroke-width="1.3" />
          <rect x="982" y="42" width="116" height="20" fill="rgba(30, 58, 138, 0.35)" stroke="#3b82f6" stroke-width="1.5" />

          <!-- 西侧结构墙段 + 通道门 -->
          <rect x="52" y="62" width="44" height="176" fill="rgba(30, 58, 138, 0.28)" stroke="#3b82f6" stroke-width="1.5" />
          <line x1="52" y1="62" x2="96" y2="112" stroke="rgba(148, 163, 184, 0.24)" stroke-width="1" />
          <line x1="96" y1="62" x2="52" y2="112" stroke="rgba(148, 163, 184, 0.24)" stroke-width="1" />
          <!-- 西侧上通道双开门 -->
          <path d="M96 242 A26 26 0 0 0 70 268 L96 268 M96 294 A26 26 0 0 1 70 268" fill="none" stroke="rgba(148, 163, 184, 0.5)" stroke-width="1.3" />
          <rect x="52" y="298" width="44" height="296" fill="rgba(30, 58, 138, 0.28)" stroke="#3b82f6" stroke-width="1.5" />
          <rect x="56" y="408" width="36" height="82" fill="rgba(100, 116, 139, 0.34)" />
          <!-- 西侧下通道门 -->
          <path d="M96 598 A28 28 0 0 0 68 626 L96 626 M96 654 A28 28 0 0 1 68 626" fill="none" stroke="rgba(148, 163, 184, 0.5)" stroke-width="1.3" />

          <!-- 东侧结构墙段 + 通道门 -->
          <rect x="1054" y="62" width="44" height="176" fill="rgba(30, 58, 138, 0.28)" stroke="#3b82f6" stroke-width="1.5" />
          <line x1="1054" y1="62" x2="1098" y2="112" stroke="rgba(148, 163, 184, 0.24)" stroke-width="1" />
          <line x1="1098" y1="62" x2="1054" y2="112" stroke="rgba(148, 163, 184, 0.24)" stroke-width="1" />
          <!-- 东侧上通道门 -->
          <path d="M1054 242 A26 26 0 0 1 1080 268 L1054 268 M1054 294 A26 26 0 0 0 1080 268" fill="none" stroke="rgba(148, 163, 184, 0.5)" stroke-width="1.3" />
          <rect x="1054" y="298" width="44" height="296" fill="rgba(30, 58, 138, 0.28)" stroke="#3b82f6" stroke-width="1.5" />
          <rect x="1058" y="408" width="36" height="82" fill="rgba(100, 116, 139, 0.34)" />
          <!-- 东侧摊主入口示意箭头 -->
          <path d="M1050 444 L1038 450 L1050 456" fill="none" stroke="#7dd3fc" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
          <!-- 东侧下通道门 -->
          <path d="M1054 598 A28 28 0 0 1 1082 626 L1054 626 M1054 654 A28 28 0 0 0 1082 626" fill="none" stroke="rgba(148, 163, 184, 0.5)" stroke-width="1.3" />

          <!-- 底部结构立柱与中轴方柱 -->
          <rect x="234" y="778" width="26" height="26" rx="3" fill="rgba(148, 163, 184, 0.38)" stroke="rgba(148, 163, 184, 0.55)" stroke-width="1" />
          <rect x="546" y="766" width="54" height="54" rx="4" fill="none" stroke="rgba(148, 163, 184, 0.45)" stroke-width="2.4" />
          <rect x="562" y="782" width="22" height="22" rx="2" fill="rgba(148, 163, 184, 0.42)" />
          <rect x="886" y="778" width="26" height="26" rx="3" fill="rgba(148, 163, 184, 0.38)" stroke="rgba(148, 163, 184, 0.55)" stroke-width="1" />

          <!-- 底部场馆红线边界 -->
          <line x1="16" y1="834" x2="1184" y2="834" stroke="rgba(244, 63, 94, 0.72)" stroke-width="2.4" />
        </g>

        <!-- 北侧外部：参展人员签到区 -->
        <g class="venue-landmark">
          <rect
            :x="layout.landmarks.visitorCheckin.x"
            :y="layout.landmarks.visitorCheckin.y"
            :width="layout.landmarks.visitorCheckin.w"
            :height="layout.landmarks.visitorCheckin.h"
            rx="8"
            :fill="`url(#${checkinGradId})`"
            stroke="rgba(56, 189, 248, 0.55)"
            stroke-width="1.3"
          />
          <text
            :x="layout.landmarks.visitorCheckin.x + layout.landmarks.visitorCheckin.w / 2"
            :y="layout.landmarks.visitorCheckin.y + 21"
            text-anchor="middle"
            font-size="14"
            font-weight="700"
            fill="#bae6fd"
          >
            {{ layout.landmarks.visitorCheckin.label }}
          </text>
        </g>

        <!-- 顶部中央：舞台 + 签约台 + 分隔线 -->
        <g class="venue-landmark">
          <rect
            :x="layout.landmarks.stage.x"
            :y="layout.landmarks.stage.y"
            :width="layout.landmarks.stage.w"
            :height="layout.landmarks.stage.h"
            rx="8"
            :fill="`url(#${stageGradId})`"
            stroke="rgba(147, 197, 253, 0.65)"
            stroke-width="1.5"
          />
          <text
            :x="layout.landmarks.stage.x + layout.landmarks.stage.w / 2"
            :y="layout.landmarks.stage.y + 34"
            text-anchor="middle"
            font-size="17"
            font-weight="800"
            fill="#ffffff"
            letter-spacing="1.5"
          >
            {{ layout.landmarks.stage.label }}
          </text>
          <line
            :x1="layout.landmarks.stageDivider.x1"
            :y1="layout.landmarks.stageDivider.y"
            :x2="layout.landmarks.stageDivider.x2"
            :y2="layout.landmarks.stageDivider.y"
            stroke="rgba(248, 113, 113, 0.68)"
            stroke-width="1.8"
          />
        </g>

        <!-- 左上：签约登记 -->
        <g class="venue-landmark">
          <rect
            :x="layout.landmarks.signingReg.x"
            :y="layout.landmarks.signingReg.y"
            :width="layout.landmarks.signingReg.w"
            :height="layout.landmarks.signingReg.h"
            rx="7"
            fill="rgba(251, 146, 60, 0.24)"
            stroke="rgba(251, 146, 60, 0.72)"
            stroke-width="1.3"
          />
          <text
            v-for="(ch, idx) in verticalChars(layout.landmarks.signingReg.label)"
            :key="`reg-${idx}`"
            :x="layout.landmarks.signingReg.x + layout.landmarks.signingReg.w / 2"
            :y="layout.landmarks.signingReg.y + 52 + idx * 26"
            text-anchor="middle"
            font-size="14"
            font-weight="700"
            fill="#fed7aa"
          >
            {{ ch }}
          </text>
        </g>

        <!-- 舞台下方：三排观众席 -->
        <g class="venue-audience" aria-hidden="true">
          <rect
            v-for="seat in audienceSeats"
            :key="seat.key"
            :x="seat.x"
            :y="seat.y"
            :width="seat.w"
            :height="seat.h"
            rx="3"
            fill="rgba(199, 210, 254, 0.14)"
            stroke="rgba(165, 180, 252, 0.34)"
            stroke-width="1"
          />
        </g>

        <!-- 左侧中部：签约沟通区（3 张圆桌 + 花括号 + 竖排文字） -->
        <g class="venue-landmark">
          <circle
            v-for="(cy, idx) in layout.landmarks.signingTalk.circlesY"
            :key="`talk-${idx}`"
            :cx="layout.landmarks.signingTalk.cx"
            :cy="cy"
            :r="layout.landmarks.signingTalk.r"
            fill="rgba(59, 130, 246, 0.34)"
            stroke="#60a5fa"
            stroke-width="1.5"
          />
          <path
            d="M 160 280 Q 168 280 168 294 L 168 344 Q 168 356 176 356 Q 168 356 168 368 L 168 418 Q 168 432 160 432"
            fill="none"
            stroke="rgba(147, 197, 253, 0.65)"
            stroke-width="1.4"
          />
          <text
            v-for="(ch, idx) in verticalChars(layout.landmarks.signingTalk.label)"
            :key="`talk-lbl-${idx}`"
            :x="layout.landmarks.signingTalk.labelX + 8"
            :y="314 + idx * 22"
            text-anchor="middle"
            font-size="13"
            font-weight="700"
            fill="#bfdbfe"
          >
            {{ ch }}
          </text>
        </g>

        <!-- 右侧外部：摊主签到区 -->
        <g class="venue-landmark">
          <rect
            :x="layout.landmarks.exhibitorCheckin.x"
            :y="layout.landmarks.exhibitorCheckin.y"
            :width="layout.landmarks.exhibitorCheckin.w"
            :height="layout.landmarks.exhibitorCheckin.h"
            rx="8"
            :fill="`url(#${checkinGradId})`"
            stroke="rgba(56, 189, 248, 0.55)"
            stroke-width="1.3"
          />
          <text
            v-for="(ch, idx) in verticalChars(layout.landmarks.exhibitorCheckin.label)"
            :key="`ex-${idx}`"
            :x="layout.landmarks.exhibitorCheckin.x + layout.landmarks.exhibitorCheckin.w / 2"
            :y="layout.landmarks.exhibitorCheckin.y + 42 + idx * 27"
            text-anchor="middle"
            font-size="14"
            font-weight="700"
            fill="#bae6fd"
          >
            {{ ch }}
          </text>
        </g>

        <!-- 底部左侧：控制室 -->
        <g class="venue-landmark">
          <rect
            :x="layout.landmarks.controlRoom.x"
            :y="layout.landmarks.controlRoom.y"
            :width="layout.landmarks.controlRoom.w"
            :height="layout.landmarks.controlRoom.h"
            rx="6"
            fill="rgba(15, 23, 42, 0.72)"
            stroke="rgba(59, 130, 246, 0.55)"
            stroke-width="1.5"
          />
          <text
            :x="layout.landmarks.controlRoom.x + layout.landmarks.controlRoom.w / 2"
            :y="layout.landmarks.controlRoom.y + 68"
            text-anchor="middle"
            font-size="12"
            font-weight="700"
            fill="#94a3b8"
            letter-spacing="0.6"
          >
            {{ layout.landmarks.controlRoom.titleEn }}
          </text>
          <text
            :x="layout.landmarks.controlRoom.x + layout.landmarks.controlRoom.w / 2"
            :y="layout.landmarks.controlRoom.y + 94"
            text-anchor="middle"
            font-size="14.5"
            font-weight="700"
            fill="#cbd5e1"
          >
            {{ layout.landmarks.controlRoom.titleCn }}
          </text>
        </g>

        <!-- 底部右侧：备餐间 -->
        <g class="venue-landmark">
          <rect
            :x="layout.landmarks.foodPrep.x"
            :y="layout.landmarks.foodPrep.y"
            :width="layout.landmarks.foodPrep.w"
            :height="layout.landmarks.foodPrep.h"
            rx="6"
            fill="rgba(15, 23, 42, 0.72)"
            stroke="rgba(59, 130, 246, 0.55)"
            stroke-width="1.5"
          />
          <text
            :x="layout.landmarks.foodPrep.x + layout.landmarks.foodPrep.w / 2"
            :y="layout.landmarks.foodPrep.y + 68"
            text-anchor="middle"
            font-size="12"
            font-weight="700"
            fill="#94a3b8"
            letter-spacing="0.6"
          >
            {{ layout.landmarks.foodPrep.titleEn }}
          </text>
          <text
            :x="layout.landmarks.foodPrep.x + layout.landmarks.foodPrep.w / 2"
            :y="layout.landmarks.foodPrep.y + 94"
            text-anchor="middle"
            font-size="14.5"
            font-weight="700"
            fill="#cbd5e1"
          >
            {{ layout.landmarks.foodPrep.titleCn }}
          </text>
        </g>

        <!-- 底部功能条：茶歇区域 & 签约奖+参展礼 -->
        <g class="venue-landmark">
          <rect
            :x="layout.landmarks.teaArea.x"
            :y="layout.landmarks.teaArea.y"
            :width="layout.landmarks.teaArea.w"
            :height="layout.landmarks.teaArea.h"
            rx="8"
            :fill="`url(#${teaGradId})`"
            stroke="rgba(196, 181, 253, 0.55)"
            stroke-width="1.3"
          />
          <text
            :x="layout.landmarks.teaArea.x + layout.landmarks.teaArea.w / 2"
            :y="layout.landmarks.teaArea.y + 24"
            text-anchor="middle"
            font-size="14"
            font-weight="700"
            fill="#ede9fe"
          >
            {{ layout.landmarks.teaArea.label }}
          </text>

          <rect
            :x="layout.landmarks.giftArea.x"
            :y="layout.landmarks.giftArea.y"
            :width="layout.landmarks.giftArea.w"
            :height="layout.landmarks.giftArea.h"
            rx="8"
            :fill="`url(#${teaGradId})`"
            stroke="rgba(196, 181, 253, 0.55)"
            stroke-width="1.3"
          />
          <text
            :x="layout.landmarks.giftArea.x + layout.landmarks.giftArea.w / 2"
            :y="layout.landmarks.giftArea.y + 24"
            text-anchor="middle"
            font-size="14"
            font-weight="700"
            fill="#ede9fe"
          >
            {{ layout.landmarks.giftArea.label }}
          </text>
        </g>

        <!-- 27 组双联展台两侧展板翼片（还原平面图双联展台形态） -->
        <g v-if="!layout.denseOverflow" class="venue-pair-wings" aria-hidden="true">
          <g v-for="pair in layout.pairs" :key="pair.key">
            <line
              :x1="pair.x - 10"
              :y1="pair.y + 12"
              :x2="pair.x - 1"
              :y2="pair.y + pair.h + 1"
              stroke="rgba(134, 239, 172, 0.34)"
              stroke-width="4.5"
              stroke-linecap="round"
            />
            <line
              :x1="pair.x + pair.w + 10"
              :y1="pair.y + 12"
              :x2="pair.x + pair.w + 1"
              :y2="pair.y + pair.h + 1"
              stroke="rgba(134, 239, 172, 0.34)"
              stroke-width="4.5"
              stroke-linecap="round"
            />
          </g>
        </g>

        <!-- 未占用物理展位（保留 54 展位真实编号骨架，不可点击、不计入 .map-booth） -->
        <g
          v-for="slot in layout.emptySlots"
          :key="`empty-${slot.slotId}`"
          class="map-slot map-slot--empty"
          aria-hidden="true"
        >
          <title>空展位 {{ slot.slotId }}</title>
          <rect
            :x="slot.x"
            :y="slot.y"
            :width="slot.w"
            :height="slot.h"
            rx="5"
            fill="rgba(148, 163, 184, 0.08)"
            stroke="rgba(148, 163, 184, 0.28)"
            stroke-width="1.1"
            stroke-dasharray="3 2"
          />
          <text
            :x="slot.x + slot.w / 2"
            :y="slot.y + slot.h / 2 + 4"
            text-anchor="middle"
            font-size="11.5"
            font-weight="600"
            fill="rgba(148, 163, 184, 0.45)"
          >
            {{ slot.slotId }}
          </text>
        </g>

        <!-- 已落位展台节点（可交互、按四大展区配色、支持筛选与搜索定位） -->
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
          <title>
            {{ item.booth.id }}{{ item.slotId && item.slotId !== item.booth.id ? `（展位 ${item.slotId}）` : '' }} · {{ item.booth.name }}（{{ item.booth.department }}）
          </title>

          <!-- 当展台号与物理位号不同时，在上方淡显物理位号（如 1-1）便于现场对照 -->
          <text
            v-if="item.slotId && item.slotId !== item.booth.id"
            :x="item.x + item.w / 2"
            :y="item.y - 6"
            text-anchor="middle"
            font-size="10"
            font-weight="600"
            fill="rgba(148, 163, 184, 0.72)"
          >
            {{ item.slotId }}
          </text>

          <!-- 定位脉冲光环 -->
          <rect
            v-if="item.booth.id === pulseId && isBoothVisible(item)"
            :x="item.x - 4"
            :y="item.y - 4"
            :width="item.w + 8"
            :height="item.h + 8"
            rx="8"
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
            rx="5"
            :fill="item.color"
            :fill-opacity="item.booth.id === selectedId ? 0.94 : 0.44"
            :stroke="item.booth.id === selectedId ? '#ffffff' : (normalizedQuery && isBoothVisible(item) ? '#38bdf8' : item.color)"
            :stroke-width="item.booth.id === selectedId ? 2.2 : (normalizedQuery && isBoothVisible(item) ? 2 : 1.3)"
          />
          <text
            :x="item.x + item.w / 2"
            :y="item.y + item.h / 2 + fontSizeForCell(item) * 0.36"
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
          :y="layout.viewBox.height - 8"
          text-anchor="middle"
          font-size="12"
          font-weight="500"
          fill="#7da0d6"
          letter-spacing="1.6"
        >
          2026年北研创新技术展 · 展馆场地展位分布图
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

.map-booth {
  cursor: pointer;
  transition: opacity 0.2s var(--ease-out, ease);
}

.map-booth rect {
  transition: fill-opacity 0.2s, stroke-width 0.2s, stroke 0.2s;
}

.map-booth:hover rect {
  fill-opacity: 0.82;
}

.map-booth--dimmed {
  opacity: 0.2;
}

.expo-booth-pulse {
  transform-box: fill-box;
  transform-origin: center;
  animation: expoBoothPulse 1.8s cubic-bezier(0, 0, 0.2, 1) infinite;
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

@media (prefers-reduced-motion: reduce) {
  .expo-booth-pulse {
    animation: none;
  }
}
</style>
