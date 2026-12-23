<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { fetchBooths } from '../api'
import AppIcon from '../components/AppIcon.vue'
import ExpoFloorMap from '../components/ExpoFloorMap.vue'
import { formatZoneLabel, zoneColor as paletteZoneColor } from '../utils/zonePalette'

const route = useRoute()
const router = useRouter()

const booths = ref([])
const selectedId = ref('')
const loading = ref(true)
const loadError = ref(false)

const routeHighlightId = computed(() => {
  const target = String(route.query.booth || '')
  return booths.value.some((b) => b.id === target) ? target : ''
})

async function load() {
  loading.value = true
  loadError.value = false
  try {
    booths.value = await fetchBooths()
    const target = String(route.query.booth || '')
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

function zoneColor(zone, subZone = '') {
  return paletteZoneColor(booths.value, zone, subZone)
}

const selected = computed(() => booths.value.find((b) => b.id === selectedId.value) || null)

function selectBoothId(id) {
  selectedId.value = id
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
      </div>

      <div class="map-page__head">
        <h1 class="map-page__title">展台地图</h1>
        <p class="map-page__subtitle">真实场地 54 展位一屏全览，支持按展区筛选与点击展台查看技术成果及现场专家</p>
      </div>

      <div v-if="loading" class="map-error kiosk-glass">加载中…</div>

      <div v-else-if="loadError" class="map-error kiosk-glass">
        <p>展台地图加载失败,请稍后重试。</p>
        <button class="map-error__retry" @click="load">重新加载</button>
      </div>

      <div v-else class="map-layout">
        <div class="map-canvas kiosk-glass">
          <ExpoFloorMap
            :booths="booths"
            :selected-id="selectedId"
            :highlight-id="routeHighlightId"
            @select="selectBoothId"
          />
          <p class="map-canvas__tip">
            <AppIcon name="map" :size="15" />
            点击展区筛选或轻点展台查看技术成果与现场专家
          </p>
        </div>

        <aside v-if="selected" class="booth-panel kiosk-glass">
          <div class="booth-panel__badges">
            <span class="booth-panel__id-badge" :style="{ background: zoneColor(selected.zone, selected.sub_zone) }">
              {{ selected.id }}
            </span>
            <span class="booth-panel__zone">{{ formatZoneLabel(selected.zone, selected.sub_zone) }}</span>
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

          <h3>现场专家({{ selected.experts.length }})</h3>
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
          <p>从地图中选择一个展台,查看这里的技术成果与现场专家。</p>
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
