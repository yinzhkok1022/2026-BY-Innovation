<script setup>
import { computed } from 'vue'

const props = defineProps({
  name: { type: String, required: true },
  size: { type: [Number, String], default: 16 },
})

const ICONS = {
  home: [
    { tag: 'path', d: 'M3 11.5 12 4l9 7.5M5.5 10.5V20h13v-9.5' },
  ],
  map: [
    { tag: 'path', d: 'M12 21s-6.5-5.4-6.5-10.2A6.5 6.5 0 0 1 12 4a6.5 6.5 0 0 1 6.5 6.8C18.5 15.6 12 21 12 21z' },
    { tag: 'circle', cx: 12, cy: 10.5, r: 2 },
  ],
  list: [
    { tag: 'path', d: 'M4 6h16M4 12h16M4 18h10' },
  ],
  spark: [
    { tag: 'path', d: 'M12 2l2.1 6.1L20 10.5l-5.9 2.4L12 19l-2.1-6.1L4 10.5l5.9-2.4L12 2z' },
  ],
  booth: [
    { tag: 'rect', x: 3, y: 4, width: 18, height: 16, rx: 2 },
    { tag: 'path', d: 'M8 20v-6h8v6M3 10h18' },
  ],
  dept: [
    { tag: 'path', d: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2' },
    { tag: 'circle', cx: 9, cy: 7, r: 4 },
    { tag: 'path', d: 'M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75' },
  ],
  flame: [
    { tag: 'path', d: 'M12 3c.5 3.5-2.5 5-2.5 8a4.5 4.5 0 0 0 9 0c0-3-2-5.5-3.5-7 .2 1.8-.6 3-1.8 3.2C13.6 5.4 13 4 12 3z' },
  ],
  chat: [
    { tag: 'path', d: 'M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z' },
  ],
  help: [
    { tag: 'circle', cx: 12, cy: 12, r: 9 },
    { tag: 'path', d: 'M9.5 9.5a2.5 2.5 0 0 1 4.8.8c0 1.7-2.3 2.2-2.3 3.7M12 17.5h.01' },
  ],
  bulb: [
    { tag: 'path', d: 'M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.3 1 2.3h6c0-1 .4-1.8 1-2.3A7 7 0 0 0 12 2z' },
  ],
  trophy: [
    { tag: 'path', d: 'M6 9H4.5a2.5 2.5 0 0 1 0-5H6M18 9h1.5a2.5 2.5 0 0 0 0-5H18M6 4h12v6a6 6 0 0 1-12 0V4zM9 21h6M12 16v5' },
  ],
  search: [
    { tag: 'circle', cx: 11, cy: 11, r: 7 },
    { tag: 'path', d: 'M20 20l-3.5-3.5' },
  ],
  upload: [
    { tag: 'path', d: 'M12 15V4M7 9l5-5 5 5M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3' },
  ],
  file: [
    { tag: 'path', d: 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z' },
    { tag: 'path', d: 'M14 3v5h5M9 13h6M9 17h4' },
  ],
  cpu: [
    { tag: 'rect', x: 6, y: 6, width: 12, height: 12, rx: 2 },
    { tag: 'path', d: 'M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4' },
  ],
  flask: [
    { tag: 'path', d: 'M9 3h6M10 3v5.5L4.8 18A2 2 0 0 0 6.5 21h11a2 2 0 0 0 1.7-3L14 8.5V3' },
  ],
  sliders: [
    { tag: 'path', d: 'M4 7h16M4 17h16' },
    { tag: 'circle', cx: 9, cy: 7, r: 2.5 },
    { tag: 'circle', cx: 15, cy: 17, r: 2.5 },
  ],
  target: [
    { tag: 'circle', cx: 12, cy: 12, r: 8.5 },
    { tag: 'circle', cx: 12, cy: 12, r: 4.5 },
    { tag: 'circle', cx: 12, cy: 12, r: 1.4 },
    { tag: 'path', d: 'M15.5 8.5 20.5 3.5M17 3.5h3.5V7' },
  ],
  check: [
    { tag: 'path', d: 'M5 12.5 9.8 17 19 7.5' },
  ],
  cloud: [
    { tag: 'path', d: 'M6.8 18.5h10.7a4 4 0 0 0 .7-7.9A5.6 5.6 0 0 0 7.4 8.7 4.2 4.2 0 0 0 6.8 18.5z' },
  ],
  shield: [
    { tag: 'path', d: 'M12 3 4.5 6.2v5.4c0 4.6 3.2 8.2 7.5 9.4 4.3-1.2 7.5-4.8 7.5-9.4V6.2L12 3z' },
    { tag: 'path', d: 'M9 12.2 11.1 14.3 15.4 10' },
  ],
  layers: [
    { tag: 'path', d: 'M12 3 3 8l9 5 9-5-9-5z' },
    { tag: 'path', d: 'M3 12.5 12 17.5l9-5' },
    { tag: 'path', d: 'M3 17 12 22l9-5' },
  ],
  bot: [
    { tag: 'rect', x: 4, y: 7, width: 16, height: 12, rx: 3 },
    { tag: 'path', d: 'M12 3v4M9 12.5h.01M15 12.5h.01M9 16h6' },
  ],
  bolt: [
    { tag: 'path', d: 'M13 2 4.5 13h6.5l-1 9L19.5 11H13l0-9z' },
  ],
  chart: [
    { tag: 'path', d: 'M5 19v-5M10 19V9M15 19v-8M20 19V5' },
  ],
  grid: [
    { tag: 'rect', x: 3.5, y: 3.5, width: 7, height: 7, rx: 1.5 },
    { tag: 'rect', x: 13.5, y: 3.5, width: 7, height: 7, rx: 1.5 },
    { tag: 'rect', x: 3.5, y: 13.5, width: 7, height: 7, rx: 1.5 },
    { tag: 'rect', x: 13.5, y: 13.5, width: 7, height: 7, rx: 1.5 },
  ],
  refresh: [
    { tag: 'path', d: 'M20 12a8 8 0 1 1-2.34-5.66L20 8.5M20 4v4.5h-4.5' },
  ],
  close: [
    { tag: 'path', d: 'M6 6l12 12M18 6 6 18' },
  ],
  eraser: [
    { tag: 'path', d: 'M7 20h13M5.5 15.5l8.8-8.8a2.2 2.2 0 0 1 3.1 0l2.1 2.1a2.2 2.2 0 0 1 0 3.1L12.7 18.7a2.2 2.2 0 0 1-1.6.7H8.2L5.5 16.7a1 1 0 0 1 0-1.2z' },
  ],
  'chevron-right': [
    { tag: 'path', d: 'M9 6l6 6-6 6' },
  ],
  'chevron-left': [
    { tag: 'path', d: 'M15 6l-6 6 6 6' },
  ],
  'chevron-down': [
    { tag: 'path', d: 'M6 9l6 6 6-6' },
  ],
  send: [
    { tag: 'path', d: 'M21 3 10 14M21 3l-6.5 18-3.5-7-7-3.5L21 3z' },
  ],
  image: [
    { tag: 'rect', x: 3, y: 4, width: 18, height: 16, rx: 2 },
    { tag: 'circle', cx: 8.5, cy: 9.5, r: 1.5 },
    { tag: 'path', d: 'M21 15l-5-5L5 20' },
  ],
}

const shapes = computed(() => ICONS[props.name] || ICONS.spark)
const sizeStyle = computed(() => {
  const s = typeof props.size === 'number' ? `${props.size}px` : props.size
  return { width: s, height: s }
})
</script>

<template>
  <svg
    viewBox="0 0 24 24"
    class="app-icon"
    :style="sizeStyle"
    fill="none"
    stroke="currentColor"
    stroke-width="1.9"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <template v-for="(shape, idx) in shapes" :key="idx">
      <path v-if="shape.tag === 'path'" :d="shape.d" />
      <circle v-else-if="shape.tag === 'circle'" :cx="shape.cx" :cy="shape.cy" :r="shape.r" />
      <rect
        v-else-if="shape.tag === 'rect'"
        :x="shape.x"
        :y="shape.y"
        :width="shape.width"
        :height="shape.height"
        :rx="shape.rx"
      />
    </template>
  </svg>
</template>

<style scoped>
.app-icon {
  display: inline-block;
  flex-shrink: 0;
  vertical-align: middle;
}
</style>
