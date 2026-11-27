<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  media: { type: Array, default: () => [] },
})

const items = computed(() => (Array.isArray(props.media) ? props.media.filter((m) => m?.url) : []))
const activeIndex = ref(-1)
const lightboxOpen = computed(() => activeIndex.value >= 0 && activeIndex.value < items.value.length)
const currentItem = computed(() => (lightboxOpen.value ? items.value[activeIndex.value] : null))

function openAt(index) {
  activeIndex.value = index
}

function closeLightbox() {
  activeIndex.value = -1
}

function prev() {
  if (!items.value.length) return
  activeIndex.value = (activeIndex.value - 1 + items.value.length) % items.value.length
}

function next() {
  if (!items.value.length) return
  activeIndex.value = (activeIndex.value + 1) % items.value.length
}

function onKeydown(event) {
  if (!lightboxOpen.value) return
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopImmediatePropagation()
    closeLightbox()
  } else if (event.key === 'ArrowLeft') {
    event.preventDefault()
    prev()
  } else if (event.key === 'ArrowRight') {
    event.preventDefault()
    next()
  }
}

watch(
  lightboxOpen,
  (open) => {
    if (typeof window === 'undefined') return
    if (open) window.addEventListener('keydown', onKeydown, true)
    else window.removeEventListener('keydown', onKeydown, true)
  },
  { immediate: true },
)

watch(
  () => items.value.length,
  (len) => {
    if (activeIndex.value >= len) closeLightbox()
  },
)

onUnmounted(() => {
  if (typeof window !== 'undefined') window.removeEventListener('keydown', onKeydown, true)
})
</script>

<template>
  <section v-if="items.length" class="media-gallery-card" data-testid="tech-media-gallery">
    <h3 class="media-gallery-card__title">
      <span class="icon-badge icon-badge--violet"><AppIcon name="image" :size="16" /></span>
      <span>PPT 图示与架构展示（共 {{ items.length }} 张）</span>
    </h3>

    <div class="media-grid">
      <button
        v-for="(item, idx) in items"
        :key="item.id || item.url || idx"
        type="button"
        class="media-thumb"
        :aria-label="`放大查看 ${item.caption || item.slide_title || `图示 ${idx + 1}`}`"
        @click="openAt(idx)"
      >
        <div class="media-thumb__frame">
          <img :src="item.url" :alt="item.caption || item.slide_title || '技术图示'" loading="lazy" />
          <span v-if="item.slide_no" class="media-thumb__page">P{{ item.slide_no }}</span>
        </div>
        <p class="media-thumb__caption">
          {{ item.caption || item.slide_title || `第 ${item.slide_no || idx + 1} 页图示` }}
        </p>
      </button>
    </div>

    <Teleport to="body">
      <div
        v-if="lightboxOpen && currentItem"
        class="media-lightbox"
        role="dialog"
        aria-modal="true"
        aria-label="技术图示放大预览"
        data-testid="media-lightbox"
        @click.self="closeLightbox"
      >
        <div class="media-lightbox__topbar">
          <span class="media-lightbox__counter">
            {{ activeIndex + 1 }} / {{ items.length }}
            <template v-if="currentItem.slide_no"> · 第 {{ currentItem.slide_no }} 页</template>
            <template v-if="currentItem.slide_title"> · {{ currentItem.slide_title }}</template>
          </span>
          <button
            type="button"
            class="media-lightbox__close"
            aria-label="关闭大图"
            @click="closeLightbox"
          >
            <AppIcon name="close" :size="24" />
          </button>
        </div>

        <div class="media-lightbox__stage" @click.self="closeLightbox">
          <button
            v-if="items.length > 1"
            type="button"
            class="media-lightbox__nav media-lightbox__nav--prev"
            aria-label="上一张"
            @click="prev"
          >
            <AppIcon name="chevron-left" :size="28" />
          </button>

          <img
            :src="currentItem.url"
            :alt="currentItem.caption || currentItem.slide_title || '技术图示'"
            class="media-lightbox__img"
          />

          <button
            v-if="items.length > 1"
            type="button"
            class="media-lightbox__nav media-lightbox__nav--next"
            aria-label="下一张"
            @click="next"
          >
            <AppIcon name="chevron-right" :size="28" />
          </button>
        </div>

        <p v-if="currentItem.caption || currentItem.slide_title" class="media-lightbox__caption">
          {{ currentItem.caption || currentItem.slide_title }}
        </p>
      </div>
    </Teleport>
  </section>
</template>

<style scoped>
.media-gallery-card {
  padding: 20px 22px;
  border-radius: 18px;
  background: rgba(12, 28, 66, 0.72);
  border: 1px solid rgba(56, 189, 248, 0.24);
}

.media-gallery-card__title {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 17px;
  font-weight: 700;
  color: #ffffff;
  margin-bottom: 14px;
}

.media-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
  gap: 12px;
}

.media-thumb {
  display: flex;
  flex-direction: column;
  text-align: left;
  padding: 0;
  border-radius: 14px;
  overflow: hidden;
  border: 1px solid rgba(56, 189, 248, 0.24);
  background: rgba(7, 18, 44, 0.78);
  cursor: pointer;
  transition: transform 0.18s, border-color 0.2s, box-shadow 0.2s;
}

.media-thumb:hover {
  transform: translateY(-2px);
  border-color: var(--kiosk-cyan, #22d3ee);
  box-shadow: 0 8px 22px rgba(6, 182, 212, 0.24);
}

.media-thumb__frame {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 10;
  background: #040b1d;
  overflow: hidden;
}

.media-thumb__frame img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.media-thumb__page {
  position: absolute;
  top: 8px;
  left: 8px;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(5, 13, 34, 0.82);
  border: 1px solid rgba(56, 189, 248, 0.35);
  color: #67e8f9;
  font-size: 11.5px;
  font-weight: 700;
}

.media-thumb__caption {
  padding: 9px 12px;
  font-size: 13px;
  line-height: 1.45;
  color: var(--kiosk-text-2, #cbd5e1);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.media-lightbox {
  position: fixed;
  inset: 0;
  z-index: 120;
  background: rgba(2, 6, 20, 0.92);
  backdrop-filter: blur(10px);
  display: flex;
  flex-direction: column;
  padding: 20px 28px 24px;
}

.media-lightbox__topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-shrink: 0;
}

.media-lightbox__counter {
  padding: 6px 16px;
  border-radius: 999px;
  background: rgba(15, 34, 78, 0.82);
  border: 1px solid rgba(56, 189, 248, 0.3);
  color: #e2e8f0;
  font-size: 14px;
  font-weight: 600;
}

.media-lightbox__close {
  width: 52px;
  height: 52px;
  border-radius: 50%;
  border: 1px solid rgba(56, 189, 248, 0.45);
  background: rgba(18, 40, 88, 0.86);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.media-lightbox__stage {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 18px;
  padding: 16px 0;
}

.media-lightbox__img {
  max-width: min(86vw, 1280px);
  max-height: 76vh;
  object-fit: contain;
  border-radius: 14px;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.6);
  background: #071330;
}

.media-lightbox__nav {
  width: 54px;
  height: 54px;
  border-radius: 50%;
  border: 1px solid rgba(56, 189, 248, 0.45);
  background: rgba(15, 34, 78, 0.86);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}

.media-lightbox__nav:hover,
.media-lightbox__close:hover {
  border-color: #22d3ee;
  background: rgba(34, 211, 238, 0.24);
}

.media-lightbox__caption {
  text-align: center;
  color: #e2e8f0;
  font-size: 15px;
  line-height: 1.55;
  max-width: 900px;
  margin: 0 auto;
  flex-shrink: 0;
}
</style>
