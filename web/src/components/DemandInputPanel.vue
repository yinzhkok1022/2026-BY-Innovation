<script setup>
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { MAX_QUERY_LEN, canSubmitMatch } from '../utils/matchQuery'

const props = defineProps({
  query: { type: String, default: '' },
  selectedTags: { type: Array, default: () => [] },
  primaryTags: { type: Array, default: () => [] },
  extraTags: { type: Array, default: () => [] },
  quickPrompts: { type: Array, default: () => [] },
  matching: { type: Boolean, default: false },
  keyboardOpen: { type: Boolean, default: false },
})

const emit = defineEmits([
  'update:query',
  'toggle-tag',
  'clear-tags',
  'clear-query',
  'quick-prompt',
  'submit',
])

const textareaEl = ref(null)
const isComposing = ref(false)
const showMoreTags = ref(false)
const hintPulse = ref(false)

let pulseTimer = null

const canSubmit = computed(() => canSubmitMatch(props.query, props.selectedTags))
const charCount = computed(() => String(props.query || '').length)
const extraSelectedCount = computed(() =>
  props.extraTags.filter((tag) => props.selectedTags.includes(tag)).length,
)

function onInput(event) {
  const value = String(event.target.value || '').slice(0, MAX_QUERY_LEN)
  emit('update:query', value)
}

function onCompositionStart() {
  isComposing.value = true
}

function onCompositionEnd(event) {
  isComposing.value = false
  onInput(event)
}

function onKeydown(event) {
  // 中文拼音/手写输入法选词期间回车绝不误触提交;Ctrl/Cmd+Enter 快速提交
  if (isComposing.value || event.isComposing) return
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault()
    triggerSubmit()
  }
}

function focusTextarea() {
  textareaEl.value?.focus()
}

function onClearQuery() {
  emit('clear-query')
  focusTextarea()
}

function onQuickPrompt(prompt) {
  showMoreTags.value = false
  emit('quick-prompt', prompt.query)
}

function triggerSubmit() {
  if (props.matching) return
  if (!canSubmit.value) {
    hintPulse.value = true
    if (pulseTimer) clearTimeout(pulseTimer)
    pulseTimer = setTimeout(() => {
      hintPulse.value = false
    }, 1500)
    focusTextarea()
    return
  }
  showMoreTags.value = false
  emit('submit')
}
</script>

<template>
  <section
    :class="[
      'demand-panel kiosk-glass',
      {
        'demand-panel--keyboard': keyboardOpen,
        'demand-panel--pulse': hintPulse,
      },
    ]"
    aria-label="技术需求输入区"
  >
    <header class="demand-panel__head">
      <div class="demand-panel__badge" aria-hidden="true">
        <AppIcon name="target" :size="30" />
      </div>
      <div class="demand-panel__titles">
        <h2>告诉我你的技术需求</h2>
        <p v-if="!keyboardOpen">我们的 AI 将为您推荐最合适技术成果与合作团队</p>
      </div>
    </header>

    <!-- 大号手写/输入法友好输入框(含内置快捷提问词底栏) -->
    <div class="demand-box" @click="focusTextarea">
      <div class="demand-box__toolbar">
        <span class="demand-box__mode-tip">支持手写笔输入、输入法打字，或直接点选下方标签</span>
        <button
          v-if="charCount > 0"
          type="button"
          class="demand-box__clear"
          data-testid="clear-query-btn"
          @click.stop="onClearQuery"
        >
          <AppIcon name="eraser" :size="15" />
          <span>清空</span>
        </button>
      </div>

      <textarea
        ref="textareaEl"
        class="demand-box__textarea kiosk-scroll"
        :value="query"
        :maxlength="MAX_QUERY_LEN"
        enterkeyhint="search"
        rows="4"
        aria-label="描述你的技术需求"
        placeholder="例如：我们希望在业务系统中引入AI智能问答能力，希望有相关的技术团队支持..."
        @input="onInput"
        @compositionstart="onCompositionStart"
        @compositionend="onCompositionEnd"
        @keydown="onKeydown"
      />

      <div class="demand-box__meta">
        <span v-if="hintPulse" class="demand-box__hint">请先写下需求，或点选下方任意需求标签</span>
        <span v-else class="demand-box__hint demand-box__hint--subtle">不打字也可直接点标签匹配</span>
        <span class="demand-box__count" :class="{ 'demand-box__count--full': charCount >= MAX_QUERY_LEN }">
          {{ charCount }} / {{ MAX_QUERY_LEN }}
        </span>
      </div>

      <div v-if="!keyboardOpen && quickPrompts.length" class="demand-box__prompts" @click.stop>
        <span class="demand-box__prompts-label">快捷提问词</span>
        <div class="demand-box__prompts-list kiosk-scroll">
          <button
            v-for="(item, idx) in quickPrompts"
            :key="item.id || idx"
            type="button"
            class="prompt-chip"
            data-testid="quick-prompt-chip"
            @click="onQuickPrompt(item)"
          >
            <AppIcon :name="item.icon || 'bulb'" :size="15" class="prompt-chip__icon" />
            <span>{{ item.label }}</span>
          </button>
        </div>
      </div>
    </div>

    <!-- 多选需求标签区 -->
    <div class="demand-tags">
      <div class="demand-tags__head">
        <div class="demand-tags__title">
          <span>需求标签</span>
          <span class="demand-tags__sub">
            {{ selectedTags.length ? `（已选 ${selectedTags.length} 项）` : '（可多选，免打字直搜）' }}
          </span>
        </div>
        <button
          v-if="selectedTags.length"
          type="button"
          class="demand-tags__reset"
          @click="emit('clear-tags')"
        >
          清除已选
        </button>
      </div>

      <div class="demand-tags__grid">
        <button
          v-for="tag in primaryTags"
          :key="tag"
          type="button"
          :class="['tag-chip', { 'tag-chip--active': selectedTags.includes(tag) }]"
          :aria-pressed="selectedTags.includes(tag)"
          @click="emit('toggle-tag', tag)"
        >
          <AppIcon v-if="selectedTags.includes(tag)" name="check" :size="15" />
          <span>{{ tag }}</span>
        </button>

        <button
          v-if="extraTags.length"
          type="button"
          :class="[
            'tag-chip tag-chip--more',
            { 'tag-chip--active': showMoreTags || extraSelectedCount > 0 },
          ]"
          :aria-expanded="showMoreTags"
          data-testid="more-tags-btn"
          @click="showMoreTags = !showMoreTags"
        >
          <span>{{ extraSelectedCount ? `其他(${extraSelectedCount})` : '其他' }}</span>
          <AppIcon
            name="chevron-down"
            :size="15"
            :class="['tag-chip__arrow', { 'tag-chip__arrow--open': showMoreTags }]"
          />
        </button>
      </div>

      <!-- 展开的「其他」全标签浮层,不撑爆 16:9 主屏高度 -->
      <transition name="fade-pop">
        <div v-if="showMoreTags && extraTags.length" class="more-tags-popover kiosk-scroll">
          <div class="more-tags-popover__head">
            <span>更多领域与技术标签</span>
            <button type="button" class="more-tags-popover__close" @click="showMoreTags = false">
              完成选择
            </button>
          </div>
          <div class="more-tags-popover__grid">
            <button
              v-for="tag in extraTags"
              :key="tag"
              type="button"
              :class="['tag-chip tag-chip--sm', { 'tag-chip--active': selectedTags.includes(tag) }]"
              :aria-pressed="selectedTags.includes(tag)"
              @click="emit('toggle-tag', tag)"
            >
              <AppIcon v-if="selectedTags.includes(tag)" name="check" :size="14" />
              <span>{{ tag }}</span>
            </button>
          </div>
        </div>
      </transition>
    </div>

    <!-- 超大发光 CTA 按钮 -->
    <div class="demand-panel__footer">
      <button
        type="button"
        :class="[
          'cta-btn',
          {
            'cta-btn--ready': canSubmit && !matching,
            'cta-btn--loading': matching,
          },
        ]"
        :disabled="matching"
        data-testid="match-submit-btn"
        @click="triggerSubmit"
      >
        <span class="cta-btn__halo" aria-hidden="true" />
        <AppIcon name="spark" :size="22" class="cta-btn__icon" />
        <span>{{ matching ? '正在智能匹配...' : '一键匹配' }}</span>
      </button>
    </div>
  </section>
</template>

<style scoped>
.demand-panel {
  display: flex;
  flex-direction: column;
  gap: clamp(14px, 1.6vh, 22px);
  padding: clamp(18px, 2.2vh, 28px) clamp(18px, 1.8vw, 28px);
  height: 100%;
  min-height: 0;
}

.demand-panel--keyboard {
  gap: 10px;
  padding: 12px 18px;
}

.demand-panel__head {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-shrink: 0;
}

.demand-panel__badge {
  width: 56px;
  height: 56px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #ffffff;
  background: radial-gradient(circle at 30% 25%, #38bdf8 0%, #0ea5e9 52%, #2563eb 100%);
  box-shadow: 0 0 24px rgba(14, 165, 233, 0.58), inset 0 2px 4px rgba(255, 255, 255, 0.45);
  flex-shrink: 0;
}

.demand-panel--keyboard .demand-panel__badge {
  width: 40px;
  height: 40px;
}

.demand-panel__titles h2 {
  font-size: clamp(20px, 1.55vw, 26px);
  font-weight: 800;
  color: #ffffff;
  letter-spacing: 0.8px;
  line-height: 1.25;
}

.demand-panel__titles p {
  margin-top: 4px;
  font-size: 14px;
  color: var(--kiosk-text-3);
}

/* 大尺寸手写/输入法输入框 */
.demand-box {
  flex: 1;
  min-height: 170px;
  display: flex;
  flex-direction: column;
  border-radius: 18px;
  background: linear-gradient(180deg, rgba(16, 36, 78, 0.86) 0%, rgba(11, 24, 58, 0.92) 100%);
  border: 1.5px solid rgba(56, 189, 248, 0.34);
  box-shadow: inset 0 2px 14px rgba(2, 6, 23, 0.5);
  overflow: hidden;
  cursor: text;
  transition: border-color 0.22s, box-shadow 0.22s;
}

.demand-box:focus-within {
  border-color: var(--kiosk-cyan);
  box-shadow:
    inset 0 2px 14px rgba(2, 6, 23, 0.45),
    0 0 0 3px rgba(34, 211, 238, 0.2),
    0 0 26px rgba(56, 189, 248, 0.28);
}

.demand-panel--pulse .demand-box {
  border-color: var(--kiosk-gold);
  box-shadow: 0 0 0 3px rgba(251, 191, 36, 0.24);
}

.demand-box__toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 14px 4px 18px;
  min-height: 40px;
}

.demand-box__mode-tip {
  font-size: 12.5px;
  color: rgba(148, 179, 228, 0.78);
}

.demand-box__clear {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 34px;
  padding: 0 12px;
  border-radius: 999px;
  border: 1px solid rgba(148, 163, 184, 0.32);
  background: rgba(30, 58, 118, 0.72);
  color: #e2eeff;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.18s, border-color 0.18s;
}

.demand-box__clear:hover {
  background: rgba(56, 189, 248, 0.22);
  border-color: var(--kiosk-sky);
}

.demand-box__textarea {
  flex: 1;
  width: 100%;
  min-height: 92px;
  resize: none;
  border: none;
  outline: none;
  background: transparent;
  padding: 8px 18px 6px;
  font-size: clamp(17px, 1.25vw, 20px);
  line-height: 1.65;
  color: #ffffff;
  caret-color: var(--kiosk-cyan);
}

.demand-box__textarea::placeholder {
  color: rgba(162, 188, 232, 0.62);
}

.demand-box__meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 4px 18px 10px;
  font-size: 13px;
}

.demand-box__hint {
  color: var(--kiosk-gold);
  font-weight: 600;
}

.demand-box__hint--subtle {
  color: rgba(134, 160, 209, 0.72);
  font-weight: 400;
}

.demand-box__count {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  color: var(--kiosk-text-3);
  font-size: 13px;
}

.demand-box__count--full {
  color: var(--kiosk-gold);
}

/* 输入框底栏：快捷提问词 */
.demand-box__prompts {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: rgba(7, 17, 43, 0.66);
  border-top: 1px solid rgba(56, 189, 248, 0.16);
}

.demand-box__prompts-label {
  flex-shrink: 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--kiosk-text-3);
}

.demand-box__prompts-list {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.prompt-chip {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 36px;
  padding: 0 13px;
  border-radius: 999px;
  border: 1px solid rgba(96, 165, 250, 0.28);
  background: rgba(24, 48, 102, 0.72);
  color: #dbeafe;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: border-color 0.2s, background 0.2s, transform 0.15s;
  white-space: nowrap;
}

.prompt-chip:hover {
  border-color: var(--kiosk-cyan);
  background: rgba(34, 72, 148, 0.88);
  color: #ffffff;
}

.prompt-chip:active {
  transform: scale(0.97);
}

.prompt-chip__icon {
  color: var(--kiosk-gold);
}

/* 多选需求标签区 */
.demand-tags {
  position: relative;
  flex-shrink: 0;
}

.demand-tags__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.demand-tags__title {
  font-size: 16px;
  font-weight: 700;
  color: #eaf3ff;
}

.demand-tags__sub {
  font-size: 13.5px;
  font-weight: 500;
  color: var(--kiosk-sky);
}

.demand-tags__reset {
  border: none;
  background: transparent;
  color: var(--kiosk-text-3);
  font-size: 13.5px;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 8px;
}

.demand-tags__reset:hover {
  color: #ffffff;
  background: rgba(56, 189, 248, 0.14);
}

.demand-tags__grid {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.tag-chip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 44px;
  padding: 0 18px;
  border-radius: 999px;
  border: 1.5px solid rgba(96, 165, 250, 0.32);
  background: rgba(15, 34, 78, 0.74);
  color: #dcebff;
  font-size: 15px;
  font-weight: 500;
  cursor: pointer;
  transition: border-color 0.2s, background 0.2s, color 0.2s, box-shadow 0.2s, transform 0.14s;
}

.tag-chip:hover {
  border-color: var(--kiosk-sky);
  background: rgba(25, 56, 122, 0.88);
}

.tag-chip:active {
  transform: scale(0.96);
}

.tag-chip--active {
  border-color: var(--kiosk-cyan);
  background: linear-gradient(95deg, rgba(14, 165, 233, 0.44) 0%, rgba(124, 58, 237, 0.44) 100%);
  color: #ffffff;
  font-weight: 700;
  box-shadow: 0 0 18px rgba(34, 211, 238, 0.34), inset 0 1px 0 rgba(255, 255, 255, 0.28);
}

.tag-chip--sm {
  min-height: 40px;
  padding: 0 15px;
  font-size: 14px;
}

.tag-chip__arrow {
  transition: transform 0.2s var(--ease-out);
}

.tag-chip__arrow--open {
  transform: rotate(180deg);
}

/* 展开的「其他」全标签浮层 */
.more-tags-popover {
  position: absolute;
  left: 0;
  right: 0;
  bottom: calc(100% + 10px);
  max-height: 280px;
  overflow-y: auto;
  padding: 16px;
  border-radius: 18px;
  background: rgba(7, 19, 49, 0.96);
  border: 1.5px solid rgba(56, 189, 248, 0.45);
  box-shadow: 0 18px 46px rgba(2, 6, 23, 0.78);
  backdrop-filter: blur(18px);
  z-index: 20;
}

.more-tags-popover__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
  font-size: 14px;
  font-weight: 700;
  color: #dbeafe;
}

.more-tags-popover__close {
  min-height: 36px;
  padding: 0 14px;
  border-radius: 999px;
  border: 1px solid rgba(56, 189, 248, 0.45);
  background: rgba(14, 165, 233, 0.2);
  color: #ffffff;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}

.more-tags-popover__grid {
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
}

.fade-pop-enter-active,
.fade-pop-leave-active {
  transition: opacity 0.2s var(--ease-out), transform 0.2s var(--ease-out);
}

.fade-pop-enter-from,
.fade-pop-leave-to {
  opacity: 0;
  transform: translateY(8px);
}

/* 主 CTA 按钮 */
.demand-panel__footer {
  flex-shrink: 0;
  padding-top: 2px;
}

.cta-btn {
  position: relative;
  width: 100%;
  min-height: 62px;
  border-radius: 999px;
  border: 1px solid rgba(165, 243, 252, 0.45);
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  font-size: 20px;
  font-weight: 800;
  letter-spacing: 2px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  cursor: pointer;
  overflow: hidden;
  opacity: 0.72;
  box-shadow:
    0 10px 30px rgba(37, 99, 235, 0.45),
    0 0 24px rgba(34, 211, 238, 0.34),
    inset 0 1px 0 rgba(255, 255, 255, 0.45);
  transition: transform 0.16s var(--ease-out), box-shadow 0.22s, filter 0.22s, opacity 0.22s;
}

.cta-btn--ready {
  opacity: 1;
  box-shadow:
    0 12px 34px rgba(59, 130, 246, 0.56),
    0 0 34px rgba(34, 211, 238, 0.5),
    inset 0 1px 0 rgba(255, 255, 255, 0.55);
}

.cta-btn:hover:not(:disabled) {
  filter: brightness(1.08);
  transform: translateY(-1px);
}

.cta-btn:active:not(:disabled) {
  transform: scale(0.98);
}

.cta-btn--loading {
  opacity: 0.92;
  cursor: wait;
}

.cta-btn__halo {
  position: absolute;
  inset: 0;
  background: linear-gradient(110deg, transparent 22%, rgba(255, 255, 255, 0.26) 50%, transparent 78%);
  transform: translateX(-100%);
  animation: ctaSweep 3.8s ease-in-out infinite;
  pointer-events: none;
}

.cta-btn__icon {
  filter: drop-shadow(0 0 8px rgba(255, 255, 255, 0.65));
}

@keyframes ctaSweep {
  0%, 55% { transform: translateX(-110%); }
  100% { transform: translateX(115%); }
}

.demand-panel--keyboard .cta-btn {
  min-height: 52px;
  font-size: 18px;
}
</style>
