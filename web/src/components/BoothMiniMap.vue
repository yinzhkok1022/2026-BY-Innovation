<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { zoneColor as paletteZoneColor } from '../utils/zonePalette'

const props = defineProps({
  booths: { type: Array, default: () => [] },
  // 需要定位图钉标记的展台 id(如首个推荐结果所在展台),空字符串不显示图钉
  highlightId: { type: String, default: '' },
})

const router = useRouter()

function zoneColor(zone) {
  return paletteZoneColor(props.booths, zone)
}

const pinBooth = computed(() => props.booths.find((b) => b.id === props.highlightId) || null)

// 只取坐标完整的展台参与取景/渲染,任一脏数据(非数值 x/y/w/h)不至于让整张地图消失
const validBooths = computed(() =>
  props.booths.filter(
    (b) => [b.x, b.y, b.w, b.h].every((v) => Number.isFinite(v)),
  ),
)

// 展台坐标只占图纸一角时按内容包围盒自适应取景,并锁定 100:60 外框比例
const fit = computed(() => {
  if (!validBooths.value.length) {
    return { x: 0, y: 0, w: 100, h: 60, labelSize: 2.8, pinScale: 1 }
  }
  const pad = 2
  const minX = Math.min(...validBooths.value.map((b) => b.x)) - pad
  const minY = Math.min(...validBooths.value.map((b) => b.y)) - pad
  const maxX = Math.max(...validBooths.value.map((b) => b.x + b.w)) + pad
  const maxY = Math.max(...validBooths.value.map((b) => b.y + b.h)) + pad
  const cx = (minX + maxX) / 2
  const cy = (minY + maxY) / 2
  let w = maxX - minX
  let h = maxY - minY
  const ratio = 100 / 60
  if (w / h < ratio) w = h * ratio
  else h = w / ratio
  return {
    x: cx - w / 2,
    y: cy - h / 2,
    w,
    h,
    labelSize: Math.max(2.6, w / 15),
    // 图钉高度约为地图高度的 20%,避免过大遮挡展台
    pinScale: Math.min(1.2, Math.max(0.7, (h * 0.2) / 9.4)),
  }
})

function goMap(booth) {
  router.push('/map?booth=' + encodeURIComponent(booth.id))
}
</script>

<template>
  <div class="booth-mini-map">
    <svg
      :viewBox="`${fit.x} ${fit.y} ${fit.w} ${fit.h}`"
      role="img"
      aria-label="展台迷你地图"
    >
      <rect :x="fit.x" :y="fit.y" :width="fit.w" :height="fit.h" rx="4" fill="#e4eaff" />
      <g
        v-for="booth in validBooths"
        :key="booth.id"
        class="booth-mini-map__booth"
        role="button"
        tabindex="0"
        :aria-label="`展台 ${booth.id} ${booth.name}`"
        @click="goMap(booth)"
        @keydown.enter.prevent="goMap(booth)"
        @keydown.space.prevent="goMap(booth)"
      >
        <rect
          :x="booth.x"
          :y="booth.y"
          :width="booth.w"
          :height="booth.h"
          rx="1.4"
          :fill="zoneColor(booth.zone)"
          opacity="0.4"
          :stroke="zoneColor(booth.zone)"
          stroke-width="0.5"
        />
        <text
          :x="booth.x + booth.w / 2"
          :y="booth.y + booth.h / 2 + fit.labelSize * 0.35"
          text-anchor="middle"
          :font-size="fit.labelSize"
          font-weight="700"
          fill="#31408e"
        >{{ booth.id }}</text>
      </g>
      <g
        v-if="pinBooth"
        class="booth-mini-map__pin"
        :transform="`translate(${pinBooth.x + pinBooth.w / 2}, ${pinBooth.y + pinBooth.h / 2}) scale(${fit.pinScale})`"
      >
        <path
          d="M0,0 C-2.6,-4.8 -3.8,-6.9 -3.8,-9.4 A3.8,3.8 0 1 1 3.8,-9.4 C3.8,-6.9 2.6,-4.8 0,0 Z"
          fill="#6d5bd0"
          stroke="#ffffff"
          stroke-width="0.5"
        />
        <circle cx="0" cy="-9.4" r="1.5" fill="#ffffff" />
      </g>
    </svg>
  </div>
</template>

<style scoped>
.booth-mini-map {
  border-radius: 12px;
  overflow: hidden;
}

.booth-mini-map svg {
  display: block;
  width: 100%;
  height: auto;
}

.booth-mini-map__booth {
  cursor: pointer;
}

.booth-mini-map__booth:hover rect {
  opacity: 0.7;
}
</style>
