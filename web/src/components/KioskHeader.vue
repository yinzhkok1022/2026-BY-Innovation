<script setup>
import AppIcon from './AppIcon.vue'

defineProps({
  showReset: { type: Boolean, default: false },
  compact: { type: Boolean, default: false },
})

const emit = defineEmits(['open-explore', 'reset'])
</script>

<template>
  <header :class="['kiosk-header', { 'kiosk-header--compact': compact }]">
    <div class="kiosk-header__brand">
      <div class="kiosk-header__emblem" aria-hidden="true">
        <svg viewBox="0 0 44 44" fill="none">
          <defs>
            <linearGradient id="brandCubeA" x1="4" y1="6" x2="38" y2="38" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stop-color="#22d3ee" />
              <stop offset="52%" stop-color="#3b82f6" />
              <stop offset="100%" stop-color="#8b5cf6" />
            </linearGradient>
            <linearGradient id="brandCubeB" x1="36" y1="6" x2="8" y2="38" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stop-color="#7dd3fc" />
              <stop offset="100%" stop-color="#6366f1" />
            </linearGradient>
          </defs>
          <path d="M12 10.5 22 5l11 6.2-5.5 3.2-5.5-3.1-5.5 3.1v6.2l11 6.2v6.6L22 39 11 32.8v-6.4l5.5 3.1 5.5-3.1v-6.2l-10-5.7V10.5Z" fill="url(#brandCubeA)" />
          <path d="M33 11.2v6.5l-11 6.1-5.5-3.2 11-6.2 5.5-3.2Z" fill="url(#brandCubeB)" opacity="0.92" />
        </svg>
      </div>
      <div class="kiosk-header__brand-text">
        <div class="kiosk-header__brand-name">
          <span class="kiosk-header__brand-italic">北研 · 人人都是</span>
          <svg
            class="kiosk-header__brand-cx"
            viewBox="0 0 93 40"
            fill="none"
            role="img"
            aria-label="创新"
          >
            <defs>
              <linearGradient id="cxPeakGrad" x1="0" y1="2" x2="30" y2="30" gradientUnits="userSpaceOnUse">
                <stop offset="0%" stop-color="#67e8f9" />
                <stop offset="52%" stop-color="#22d3ee" />
                <stop offset="100%" stop-color="#6366f1" />
              </linearGradient>
              <linearGradient id="cxBodyGrad" x1="0" y1="10" x2="0" y2="38" gradientUnits="userSpaceOnUse">
                <stop offset="0%" stop-color="#ffffff" />
                <stop offset="72%" stop-color="#e0f2fe" />
                <stop offset="100%" stop-color="#93c5fd" />
              </linearGradient>
            </defs>
            <g transform="translate(9, 0) skewX(-11)">
              <!-- 创 · 仓字下半与立刀旁 -->
              <path
                d="M9.5 18 H22.5 V27.8 H13.8 V24.5 H18.8 V21.2 H13.2 V33.2 H21.6 V30.8 H25 V36.8 H9.5 Z"
                fill="url(#cxBodyGrad)"
                stroke="#38bdf8"
                stroke-width="0.75"
                stroke-linejoin="round"
              />
              <path
                d="M27.2 14.2 H30.8 V29.6 H27.2 Z M34.4 10.4 H38.4 V36.8 H31.2 V33.4 H34.4 Z"
                fill="url(#cxBodyGrad)"
                stroke="#38bdf8"
                stroke-width="0.75"
                stroke-linejoin="round"
              />
              <!-- 创 · 突出科技锋芒折顶 -->
              <path
                d="M17.4 1.6 L26.6 14.6 L22.2 16.6 L16.6 7.8 L3.6 30.8 L-1.6 30.8 Z"
                fill="url(#cxPeakGrad)"
                stroke="#bae6fd"
                stroke-width="0.6"
                stroke-linejoin="round"
              />
              <!-- 新 · 亲 + 斤 -->
              <path
                d="M52.4 10.2 H56.4 V13.2 H52.4 Z M44.8 13.8 H64 V16.8 H44.8 Z M48.2 17.4 H51.6 V20.6 H48.2 Z M56.8 17.4 H60.2 V20.6 H56.8 Z M43.8 21.2 H64.8 V24.2 H43.8 Z M44.4 26.8 H64.2 V29.8 H56.2 V37.2 H52.4 V29.8 H44.4 Z M47.8 30.6 L50.8 32.2 L46.4 37.2 L43.6 35.4 Z M58 31.8 L60.8 30.2 L64.6 35.2 L61.8 37 Z"
                fill="url(#cxBodyGrad)"
                stroke="#38bdf8"
                stroke-width="0.75"
                stroke-linejoin="round"
              />
              <path
                d="M84.8 10.6 L85.8 13.8 L71.6 16.8 V20.4 H86.6 V23.8 H80.8 V37.2 H77 V23.8 H71.6 V27.4 C71.6 32 70 35.4 66.8 37.6 L64.2 35.2 C66.8 33.2 67.8 30.4 67.8 27 V14 Z"
                fill="url(#cxBodyGrad)"
                stroke="#38bdf8"
                stroke-width="0.75"
                stroke-linejoin="round"
              />
            </g>
          </svg>
          <span class="kiosk-header__brand-italic">者</span>
        </div>
        <div v-if="!compact" class="kiosk-header__brand-sub">Innovate for All, All to Innovate</div>
      </div>
    </div>

    <div class="kiosk-header__center">
      <div class="kiosk-header__wing" aria-hidden="true" />
      <h1 class="kiosk-header__title">2026年北研创新技术展</h1>
      <div v-if="!compact" class="kiosk-header__tagline">
        <span class="kiosk-header__line" aria-hidden="true" />
        <span>聚AI全栈之力，筑安全技术之基，成全要素创新之势</span>
        <span class="kiosk-header__line kiosk-header__line--right" aria-hidden="true" />
      </div>
    </div>

    <div class="kiosk-header__actions">
      <button
        v-if="showReset"
        type="button"
        class="kiosk-header__pill kiosk-header__pill--ghost"
        data-testid="kiosk-reset-btn"
        @click="emit('reset')"
      >
        <AppIcon name="refresh" :size="17" />
        <span>重新开始</span>
      </button>
      <button
        type="button"
        class="kiosk-header__pill"
        data-testid="kiosk-explore-btn"
        @click="emit('open-explore', 'all')"
      >
        <AppIcon name="chart" :size="17" />
        <span>展馆速览</span>
      </button>
    </div>
  </header>
</template>

<style scoped>
.kiosk-header {
  position: relative;
  z-index: 3;
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  gap: 16px;
  padding: 12px clamp(20px, 2.4vw, 40px) 10px;
  min-height: 82px;
  transition: min-height 0.22s var(--ease-out), padding 0.22s var(--ease-out);
}

.kiosk-header--compact {
  min-height: 58px;
  padding-top: 6px;
  padding-bottom: 6px;
}

.kiosk-header__brand {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.kiosk-header__emblem {
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  filter: drop-shadow(0 0 14px rgba(56, 189, 248, 0.45));
}

.kiosk-header--compact .kiosk-header__emblem {
  width: 34px;
  height: 34px;
}

.kiosk-header__emblem svg {
  width: 100%;
  height: 100%;
  display: block;
}

.kiosk-header__brand-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.kiosk-header__brand-name {
  display: inline-flex;
  align-items: flex-end;
  white-space: nowrap;
  font-size: clamp(16px, 1.35vw, 22px);
  font-weight: 500;
  letter-spacing: 0.8px;
  color: var(--kiosk-text-1);
  line-height: 1.1;
  text-shadow: 0 0 12px rgba(56, 189, 248, 0.25);
}

.kiosk-header__brand-italic {
  display: inline-block;
  transform: skewX(-11deg);
}

.kiosk-header__brand-cx {
  height: 1.48em;
  width: auto;
  margin: 0 0.02em -0.06em 0.04em;
  flex-shrink: 0;
  filter: drop-shadow(0 0 8px rgba(56, 189, 248, 0.38));
}

.kiosk-header__brand-sub {
  margin-top: 4px;
  font-size: clamp(12px, 0.98vw, 15px);
  font-style: italic;
  font-weight: 400;
  color: var(--kiosk-text-2);
  letter-spacing: 0.9px;
  white-space: nowrap;
  opacity: 0.92;
}

.kiosk-header__center {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 2px clamp(24px, 4vw, 64px) 6px;
}

/* 参考图顶部中央的科技发光梯形翼线装饰 */
.kiosk-header__wing {
  position: absolute;
  inset: -12px -36px -4px;
  background: linear-gradient(180deg, rgba(37, 99, 235, 0.26) 0%, rgba(14, 165, 233, 0.08) 72%, transparent 100%);
  clip-path: polygon(8% 0%, 92% 0%, 100% 100%, 0% 100%);
  border-bottom: 1.5px solid rgba(56, 189, 248, 0.42);
  box-shadow: 0 10px 26px rgba(14, 165, 233, 0.16);
  pointer-events: none;
}

.kiosk-header__title {
  position: relative;
  font-size: clamp(22px, 2vw, 34px);
  font-weight: 900;
  letter-spacing: 2px;
  line-height: 1.18;
  white-space: nowrap;
  background: linear-gradient(180deg, #ffffff 15%, #c7e6ff 72%, #8ec5ff 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  filter: drop-shadow(0 0 18px rgba(56, 189, 248, 0.42));
}

.kiosk-header--compact .kiosk-header__title {
  font-size: 22px;
}

.kiosk-header__tagline {
  position: relative;
  margin-top: 5px;
  display: inline-flex;
  align-items: center;
  gap: 12px;
  font-size: clamp(12.5px, 0.9vw, 14.5px);
  color: #b7d2f8;
  letter-spacing: 1.2px;
  white-space: nowrap;
}

.kiosk-header__line {
  width: clamp(32px, 4vw, 72px);
  height: 1.5px;
  background: linear-gradient(90deg, transparent 0%, rgba(56, 189, 248, 0.85) 100%);
}

.kiosk-header__line--right {
  background: linear-gradient(90deg, rgba(139, 92, 246, 0.85) 0%, transparent 100%);
}

.kiosk-header__actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
}

.kiosk-header__pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 46px;
  padding: 0 22px;
  border-radius: 999px;
  border: 1px solid rgba(96, 165, 250, 0.42);
  background: linear-gradient(180deg, rgba(24, 52, 114, 0.85) 0%, rgba(12, 28, 68, 0.92) 100%);
  color: #eaf4ff;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 6px 20px rgba(2, 6, 23, 0.4), inset 0 1px 0 rgba(147, 197, 253, 0.25);
  transition: border-color 0.2s, transform 0.16s var(--ease-out), box-shadow 0.2s, background 0.2s;
  white-space: nowrap;
}

.kiosk-header__pill:hover {
  border-color: var(--kiosk-cyan);
  box-shadow: 0 0 22px rgba(56, 189, 248, 0.34);
}

.kiosk-header__pill:active {
  transform: scale(0.97);
}

.kiosk-header__pill--ghost {
  background: rgba(15, 31, 70, 0.65);
  border-color: rgba(148, 163, 184, 0.35);
  color: #cbd9f5;
}

@media (max-width: 960px) {
  .kiosk-header {
    grid-template-columns: auto 1fr;
    grid-template-rows: auto auto;
  }

  .kiosk-header__center {
    grid-column: 1 / -1;
    order: 3;
    padding-top: 4px;
  }

  .kiosk-header__wing {
    inset: -4px 0 -4px;
  }
}
</style>
