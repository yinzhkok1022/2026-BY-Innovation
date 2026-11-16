<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { fetchBooths } from '../api'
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

const zones = computed(() => zonesFrom(validBooths.value))

// 坐标不完整的展台不参与地图渲染,避免脏数据让整张地图空白
const validBooths = computed(() =>
  booths.value.filter((b) => [b.x, b.y, b.w, b.h].every((v) => Number.isFinite(v))),
)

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
  <div class="map-page">
    <h1>展台地图</h1>

    <div v-if="loading" class="map-error">加载中…</div>

    <div v-else-if="loadError" class="map-error">
      <p>展台地图加载失败,请稍后重试。</p>
      <button class="map-error__retry" @click="load">重新加载</button>
    </div>

    <template v-else>
    <div class="map-legend">
      <span v-for="item in zones" :key="item.zone" class="map-legend__item">
        <span class="map-legend__dot" :style="{ background: item.color }" />
        {{ item.zone }}
      </span>
    </div>

    <div class="map-layout">
      <div class="map-canvas">
        <svg viewBox="0 0 100 60" class="map-svg" role="img" aria-label="展馆平面图">
          <rect x="0" y="0" width="100" height="60" rx="3" fill="#131f52" />
          <text x="50" y="57" text-anchor="middle" font-size="2.4" fill="#5a6aa8">展馆平面示意图</text>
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
              rx="1.2"
              :fill="zoneColor(booth.zone)"
              :opacity="booth.id === selectedId ? 1 : 0.55"
              :stroke="booth.id === selectedId ? '#ffffff' : 'rgba(255,255,255,0.35)'"
              :stroke-width="booth.id === selectedId ? 0.6 : 0.25"
            />
            <text
              :x="booth.x + booth.w / 2"
              :y="booth.y + booth.h / 2 + 1"
              text-anchor="middle"
              font-size="2.6"
              font-weight="700"
              fill="#ffffff"
            >{{ booth.id }}</text>
          </g>
        </svg>
        <p class="map-canvas__tip">点击展台查看技术成果与在场专家</p>
      </div>

      <aside v-if="selected" class="booth-panel">
        <h2>{{ selected.name }}</h2>
        <p class="booth-panel__meta">
          <span>{{ selected.zone }}</span>
          <span>{{ selected.location }}</span>
          <span class="booth-panel__no">展台号: {{ selected.id }}</span>
        </p>
        <p class="booth-panel__intro">{{ selected.intro }}</p>

        <h3>本展台技术({{ selected.techs.length }})</h3>
        <ul class="booth-panel__list">
          <li v-for="tech in selected.techs" :key="tech.id">
            <button class="booth-panel__tech" @click="goTech(tech.id)">{{ tech.name }} →</button>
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

      <aside v-else class="booth-panel booth-panel--empty">
        <p>从地图中选择一个展台,查看这里的技术成果与交流专家。</p>
      </aside>
    </div>
    </template>
  </div>
</template>

<style scoped>
.map-page {
  color: #b9c2ea;
}

.map-error {
  padding: 48px;
  text-align: center;
  color: #9fb0ea;
}

.map-error__retry {
  margin-top: 12px;
  padding: 6px 18px;
  border: 1px solid #6d5bd0;
  border-radius: 999px;
  background: transparent;
  color: #9d8fee;
  cursor: pointer;
}

.map-error__retry:hover {
  background: rgba(109, 91, 208, 0.2);
}

.map-page h1 {
  color: #ffffff;
  font-size: 24px;
  margin-bottom: 14px;
}

.map-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-bottom: 18px;
}

.map-legend__item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
}

.map-legend__dot {
  width: 14px;
  height: 14px;
  border-radius: 4px;
  display: inline-block;
}

.map-layout {
  display: flex;
  gap: 24px;
  align-items: flex-start;
}

.map-canvas {
  flex: 1;
  min-width: 0;
}

.map-svg {
  width: 100%;
  height: auto;
  border-radius: 16px;
  box-shadow: 0 4px 20px rgba(10, 20, 70, 0.5);
}

.map-booth {
  cursor: pointer;
}

.map-booth:hover rect {
  opacity: 0.9;
}

.map-canvas__tip {
  margin-top: 10px;
  font-size: 13px;
  color: #6c7bb0;
}

.booth-panel {
  width: 340px;
  flex-shrink: 0;
  background: var(--card);
  border-radius: 16px;
  padding: 22px;
  color: #4a5580;
  line-height: 1.7;
}

.booth-panel--empty {
  font-size: 14px;
  text-align: center;
  padding: 40px 22px;
}

.booth-panel h2 {
  color: #1f2a55;
  font-size: 19px;
  margin-bottom: 8px;
}

.booth-panel__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  font-size: 13px;
  color: #6a76a0;
  margin-bottom: 10px;
}

.booth-panel__no {
  color: #6d5bd0;
  font-weight: 600;
}

.booth-panel__intro {
  font-size: 14px;
  margin-bottom: 14px;
}

.booth-panel h3 {
  color: #1f2a55;
  font-size: 15px;
  margin: 14px 0 8px;
}

.booth-panel__list {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: 14px;
}

.booth-panel__tech {
  border: none;
  background: #f0f2ff;
  color: #2b3a8f;
  border-radius: 8px;
  padding: 8px 12px;
  width: 100%;
  text-align: left;
  cursor: pointer;
  font-size: 14px;
}

.booth-panel__tech:hover {
  background: #6d5bd0;
  color: #fff;
}

.booth-panel__experts li {
  display: flex;
  justify-content: space-between;
  background: #f8f9ff;
  border-radius: 8px;
  padding: 8px 12px;
}

.booth-panel__experts strong {
  color: #1f2a55;
}
</style>
