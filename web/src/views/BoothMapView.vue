<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { fetchBooths } from '../api'
import AppIcon from '../components/AppIcon.vue'
import { zonesFrom, zoneColor as paletteZoneColor } from '../utils/zonePalette'

const route = useRoute()
const router = useRouter()

const booths = ref([])
const selectedId = ref('')
const loading = ref(true)
const loadError = ref(false)

async function load() {
  loading.value = true
  loadError.value = false
  try {
    booths.value = await fetchBooths()
    const target = route.query.booth
    if (target && booths.value.some((b) => b.id === target)) {
      selectedId.value = target
    }
  } catch {
    loadError.value = true
  } finally {
    loading.value = false
  }
}

onMounted(load)

watch(
  () => route.query.booth,
  (value) => {
    if (value && booths.value.some((b) => b.id === value)) {
      selectedId.value = value
    }
  },
)

const validBooths = computed(() =>
  booths.value.filter((b) => [b.x, b.y, b.w, b.h].every((v) => Number.isFinite(v))),
)
const zones = computed(() => zonesFrom(validBooths.value))

function zoneColor(zone) {
  return paletteZoneColor(validBooths.value, zone)
}

const selected = computed(() => booths.value.find((b) => b.id === selectedId.value) || null)

function selectBooth(booth) {
  selectedId.value = booth.id
}

function goTech(techId) {
  router.push('/tech/' + encodeURIComponent(techId))
}
</script>

<template>
  <div class="kiosk-subpage map-page">
    <div class="kiosk-subpage__inner">
      <div class="kiosk-subpage__topbar">
        <router-link to="/" class="kiosk-back-btn">
          <AppIcon name="chevron-left" :size="18" />
          <span>返回撮合首页</span>
        </router-link>

        <div v-if="!loading && !loadError" class="map-legend">
          <span v-for="item in zones" :key="item.zone" class="map-legend__item">
            <span class="map-legend__dot" :style="{ background: item.color }" />
            {{ item.zone }}
          </span>
        </div>
      </div>

      <div class="map-page__head">
        <h1 class="map-page__title">展台地图</h1>
        <p class="map-page__subtitle">轻点展馆平面图中的展台，查看展出技术成果与在场交流专家</p>
      </div>

      <div v-if="loading" class="map-error kiosk-glass">加载中…</div>

      <div v-else-if="loadError" class="map-error kiosk-glass">
        <p>展台地图加载失败,请稍后重试。</p>
        <button class="map-error__retry" @click="load">重新加载</button>
      </div>

      <div v-else class="map-layout">
        <div class="map-canvas kiosk-glass">
          <svg viewBox="0 0 100 60" class="map-svg" role="img" aria-label="展馆平面图">
            <defs>
              <pattern id="hallFloorGrid" width="5" height="5" patternUnits="userSpaceOnUse">
                <path d="M 5 0 L 0 0 0 5" fill="none" stroke="rgba(56,189,248,0.18)" stroke-width="0.25" />
              </pattern>
            </defs>
            <rect x="0" y="0" width="100" height="60" rx="3" fill="#071330" />
            <rect x="0" y="0" width="100" height="60" rx="3" fill="url(#hallFloorGrid)" />
            <text x="50" y="57.2" text-anchor="middle" font-size="2.2" fill="#82a5dc" letter-spacing="0.5">
              2026年北研创新技术展 · 展馆平面示意图
            </text>
            <g
              v-for="booth in validBooths"
              :key="booth.id"
              class="map-booth"
              :class="{ 'map-booth--active': booth.id === selectedId }"
              role="button"
              tabindex="0"
              :aria-label="`展台 ${booth.id} ${booth.name}`"
              @click="selectBooth(booth)"
              @keydown.enter.prevent="selectBooth(booth)"
              @keydown.space.prevent="selectBooth(booth)"
            >
              <rect
                :x="booth.x"
                :y="booth.y"
                :width="booth.w"
                :height="booth.h"
                rx="1.6"
                :fill="zoneColor(booth.zone)"
                :opacity="booth.id === selectedId ? 0.96 : 0.36"
                :stroke="booth.id === selectedId ? '#ffffff' : zoneColor(booth.zone)"
                :stroke-width="booth.id === selectedId ? 0.85 : 0.45"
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
          <p class="map-canvas__tip">
            <AppIcon name="map" :size="15" />
            点击展台查看技术成果与在场专家
          </p>
        </div>

        <aside v-if="selected" class="booth-panel kiosk-glass">
          <div class="booth-panel__badges">
            <span class="booth-panel__id-badge" :style="{ background: zoneColor(selected.zone) }">
              {{ selected.id }}
            </span>
            <span class="booth-panel__zone">{{ selected.zone }}</span>
          </div>
          <h2>{{ selected.name }}</h2>
          <p class="booth-panel__meta">
            <span>{{ selected.location }}</span>
            <span class="booth-panel__no">展台号: {{ selected.id }}</span>
          </p>
          <p class="booth-panel__intro">{{ selected.intro }}</p>

          <h3>本展台技术({{ selected.techs.length }})</h3>
          <ul class="booth-panel__list">
            <li v-for="tech in selected.techs" :key="tech.id">
              <button class="booth-panel__tech" @click="goTech(tech.id)">
                <span>{{ tech.name }}</span>
                <span>→</span>
              </button>
            </li>
          </ul>

          <h3>在场专家({{ selected.experts.length }})</h3>
          <ul class="booth-panel__list booth-panel__experts">
            <li v-for="expert in selected.experts" :key="expert.id">
              <strong>{{ expert.name }}</strong>
              <span>{{ expert.title }}</span>
            </li>
          </ul>
        </aside>

        <aside v-else class="booth-panel booth-panel--empty kiosk-glass">
          <div class="booth-panel__empty-icon">
            <AppIcon name="map" :size="26" />
          </div>
          <p>从地图中选择一个展台,查看这里的技术成果与交流专家。</p>
        </aside>
      </div>
    </div>
  </div>
</template>

<style scoped>
.map-page__head {
  margin-bottom: 18px;
}

.map-page__title {
  font-size: 28px;
  font-weight: 800;
  color: #ffffff;
}

.map-page__subtitle {
  margin-top: 6px;
  font-size: 14.5px;
  color: var(--kiosk-text-3);
}

.map-error {
  padding: 56px 24px;
  text-align: center;
  color: var(--kiosk-text-2);
}

.map-error__retry {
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

.map-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.map-legend__item {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 6px 14px;
  border-radius: 999px;
  background: rgba(12, 29, 68, 0.78);
  border: 1px solid rgba(56, 189, 248, 0.24);
  font-size: 13.5px;
  font-weight: 500;
  color: var(--kiosk-text-2);
}

.map-legend__dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  display: inline-block;
}

.map-layout {
  display: flex;
  gap: 22px;
  align-items: flex-start;
}

.map-canvas {
  flex: 1;
  min-width: 0;
  padding: 18px;
}

.map-svg {
  width: 100%;
  height: auto;
  display: block;
  border-radius: 14px;
  border: 1px solid rgba(56, 189, 248, 0.22);
}

.map-booth {
  cursor: pointer;
}

.map-booth rect {
  transition: opacity 0.2s var(--ease-out), stroke-width 0.2s;
}

.map-booth:hover rect {
  opacity: 0.78;
}

.map-canvas__tip {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13.5px;
  color: var(--kiosk-text-3);
}

.booth-panel {
  width: 360px;
  flex-shrink: 0;
  padding: 24px;
  color: var(--kiosk-text-2);
  line-height: 1.7;
}

.booth-panel--empty {
  font-size: 15px;
  text-align: center;
  padding: 58px 24px;
  color: var(--kiosk-text-3);
}

.booth-panel__empty-icon {
  width: 54px;
  height: 54px;
  margin: 0 auto 14px;
  border-radius: 16px;
  background: rgba(56, 189, 248, 0.16);
  color: var(--kiosk-cyan);
  display: flex;
  align-items: center;
  justify-content: center;
}

.booth-panel__badges {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}

.booth-panel__id-badge {
  display: inline-flex;
  align-items: center;
  padding: 4px 12px;
  border-radius: 8px;
  color: #ffffff;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 13.5px;
  font-weight: 800;
}

.booth-panel__zone {
  padding: 3px 12px;
  border-radius: 999px;
  background: rgba(15, 34, 78, 0.75);
  border: 1px solid rgba(56, 189, 248, 0.24);
  font-size: 12.5px;
  color: var(--kiosk-text-2);
}

.booth-panel h2 {
  color: #ffffff;
  font-size: 21px;
  font-weight: 800;
  margin-bottom: 6px;
}

.booth-panel__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  font-size: 14px;
  color: var(--kiosk-text-3);
  margin-bottom: 10px;
}

.booth-panel__no {
  color: var(--kiosk-cyan);
  font-weight: 700;
}

.booth-panel__intro {
  font-size: 14px;
  color: var(--kiosk-text-2);
  margin-bottom: 16px;
}

.booth-panel h3 {
  color: #ffffff;
  font-size: 15px;
  font-weight: 700;
  margin: 16px 0 10px;
}

.booth-panel__list {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.booth-panel__tech {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 46px;
  border: 1px solid rgba(56, 189, 248, 0.28);
  background: rgba(18, 42, 94, 0.76);
  color: #eaf4ff;
  border-radius: 12px;
  padding: 10px 14px;
  width: 100%;
  text-align: left;
  cursor: pointer;
  font-size: 14.5px;
  font-weight: 600;
  transition: background 0.2s, border-color 0.2s;
}

.booth-panel__tech:hover {
  background: var(--kiosk-grad-cta);
  border-color: transparent;
}

.booth-panel__experts li {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  background: rgba(7, 18, 44, 0.68);
  border: 1px solid rgba(56, 189, 248, 0.14);
  border-radius: 10px;
  padding: 10px 14px;
  font-size: 14px;
}

.booth-panel__experts strong {
  color: #ffffff;
}

@media (max-width: 960px) {
  .map-layout {
    flex-direction: column;
  }

  .booth-panel {
    width: 100%;
  }
}
</style>
