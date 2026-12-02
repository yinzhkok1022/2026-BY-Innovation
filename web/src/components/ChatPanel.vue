<script setup>
import { nextTick, ref, watch } from 'vue'
import { useChat } from '../stores/chat'
import AppIcon from './AppIcon.vue'

const chat = useChat()
const draft = ref('')
const listEl = ref(null)
const isComposing = ref(false)

const QUICK_ASKS = [
  '这项技术能解决什么业务痛点？',
  '落地效果和推广情况如何？',
  '想去展台交流应该找哪位现场专家？',
]

async function scrollToBottom() {
  await nextTick()
  if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight
}

watch(
  () => [
    chat.messages.length,
    chat.messages[chat.messages.length - 1]?.content?.length || 0,
  ],
  scrollToBottom,
)
watch(() => chat.visible, (v) => { if (v) scrollToBottom() })

async function onSend() {
  if (isComposing.value) return
  const text = draft.value
  draft.value = ''
  await chat.send(text)
}

function sendQuick(text) {
  chat.send(text)
}
</script>

<template>
  <transition name="chat-pop">
    <div v-if="chat.visible" class="chat-panel kiosk-glass">
      <header class="chat-panel__head">
        <div class="chat-panel__title-wrap">
          <span class="chat-panel__avatar" aria-hidden="true">
            <AppIcon name="spark" :size="18" />
          </span>
          <div>
            <h4>AI 导览助手</h4>
            <span v-if="chat.techId" class="chat-panel__context">话题: {{ chat.techName }}</span>
          </div>
        </div>
        <div class="chat-panel__head-actions">
          <button
            type="button"
            class="chat-panel__icon-btn"
            title="清空会话"
            aria-label="清空会话"
            @click="chat.resetConversation()"
          >
            <AppIcon name="refresh" :size="16" />
          </button>
          <button
            type="button"
            class="chat-panel__icon-btn"
            title="收起"
            aria-label="收起"
            @click="chat.closePanel()"
          >
            <AppIcon name="close" :size="16" />
          </button>
        </div>
      </header>

      <div ref="listEl" class="chat-panel__list kiosk-scroll">
        <div v-if="chat.messages.length === 0" class="chat-panel__hint">
          <p>你好！可以问我某项技术解决什么问题、适用场景，或去哪个展台找哪位现场专家交流~</p>
          <div class="chat-panel__quick">
            <button
              v-for="q in QUICK_ASKS"
              :key="q"
              type="button"
              class="chat-quick-btn"
              @click="sendQuick(q)"
            >
              {{ q }}
            </button>
          </div>
        </div>
        <div
          v-for="(msg, i) in chat.messages"
          :key="i"
          :class="[
            'chat-bubble',
            msg.role === 'user' ? 'chat-bubble--user' : '',
            msg.role === 'assistant' ? 'chat-bubble--assistant' : '',
            msg.role === 'notice' ? 'chat-bubble--notice' : '',
            chat.sending && chat.streamingContent && msg.role === 'assistant' && i === chat.messages.length - 1
              ? 'chat-bubble--streaming'
              : '',
          ]"
        >
          {{ msg.content }}
        </div>
        <div
          v-if="chat.sending && !chat.streamingContent"
          class="chat-bubble chat-bubble--assistant chat-bubble--pending"
        >
          <span class="typing-dots" aria-hidden="true"><i /><i /><i /></span>
          正在深度思考…
        </div>
      </div>

      <form class="chat-panel__input" @submit.prevent="onSend">
        <input
          v-model="draft"
          type="text"
          enterkeyhint="send"
          placeholder="输入或手写你的问题…"
          :disabled="chat.sending"
          @compositionstart="isComposing = true"
          @compositionend="isComposing = false"
        />
        <button type="submit" :disabled="chat.sending || !draft.trim()">发送</button>
      </form>
    </div>
  </transition>
</template>

<style scoped>
.chat-panel {
  position: fixed;
  right: 26px;
  bottom: 26px;
  width: min(440px, calc(100vw - 32px));
  height: min(580px, calc(100dvh - 48px));
  display: flex;
  flex-direction: column;
  background: rgba(8, 20, 50, 0.96);
  border: 1.5px solid rgba(56, 189, 248, 0.45);
  border-radius: 22px;
  box-shadow: 0 24px 64px rgba(2, 6, 23, 0.78), 0 0 32px rgba(34, 211, 238, 0.2);
  overflow: hidden;
  z-index: 100;
}

.chat-pop-enter-active,
.chat-pop-leave-active {
  transition: opacity 0.24s var(--ease-out), transform 0.24s var(--ease-out);
}

.chat-pop-enter-from,
.chat-pop-leave-to {
  opacity: 0;
  transform: translateY(16px) scale(0.97);
}

.chat-panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  background: linear-gradient(95deg, rgba(14, 165, 233, 0.32) 0%, rgba(59, 130, 246, 0.34) 55%, rgba(124, 58, 237, 0.34) 100%);
  border-bottom: 1px solid rgba(56, 189, 248, 0.24);
  color: #ffffff;
}

.chat-panel__title-wrap {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
}

.chat-panel__avatar {
  width: 38px;
  height: 38px;
  border-radius: 12px;
  background: var(--kiosk-grad-cta);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.chat-panel__head h4 {
  font-size: 16px;
  font-weight: 700;
  line-height: 1.25;
}

.chat-panel__context {
  display: block;
  font-size: 12.5px;
  color: #bae6fd;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 240px;
}

.chat-panel__head-actions {
  display: flex;
  gap: 8px;
}

.chat-panel__icon-btn {
  border: 1px solid rgba(148, 197, 255, 0.3);
  background: rgba(15, 34, 78, 0.72);
  color: #ffffff;
  width: 38px;
  height: 38px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background 0.18s, border-color 0.18s;
}

.chat-panel__icon-btn:hover {
  border-color: var(--kiosk-cyan);
  background: rgba(34, 211, 238, 0.24);
}

.chat-panel__list {
  flex: 1;
  overflow-y: auto;
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  background: rgba(5, 13, 34, 0.72);
}

.chat-panel__hint {
  font-size: 14.5px;
  line-height: 1.7;
  color: var(--kiosk-text-2);
  text-align: center;
  padding: 20px 16px;
  background: rgba(12, 28, 66, 0.65);
  border: 1px dashed rgba(56, 189, 248, 0.28);
  border-radius: 16px;
}

.chat-panel__quick {
  margin-top: 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.chat-quick-btn {
  min-height: 42px;
  padding: 8px 14px;
  border-radius: 12px;
  border: 1px solid rgba(96, 165, 250, 0.28);
  background: rgba(18, 42, 92, 0.76);
  color: #e6f2ff;
  font-size: 13.5px;
  text-align: left;
  cursor: pointer;
}

.chat-quick-btn:hover {
  border-color: var(--kiosk-cyan);
  background: rgba(26, 58, 128, 0.88);
}

.chat-bubble {
  max-width: 86%;
  padding: 12px 16px;
  border-radius: 16px;
  font-size: 14.5px;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}

.chat-bubble--user {
  align-self: flex-end;
  border-bottom-right-radius: 4px;
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  box-shadow: 0 6px 16px rgba(37, 99, 235, 0.34);
}

.chat-bubble--assistant {
  align-self: flex-start;
  border-bottom-left-radius: 4px;
  background: rgba(16, 36, 82, 0.9);
  color: #eef5ff;
  border: 1px solid rgba(56, 189, 248, 0.24);
}

.chat-bubble--notice {
  align-self: center;
  background: transparent;
  color: var(--kiosk-text-3);
  font-size: 12.5px;
  padding: 2px;
}

.chat-bubble--pending {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--kiosk-text-2);
}

.chat-bubble--streaming::after {
  content: '';
  display: inline-block;
  width: 7px;
  height: 15px;
  margin-left: 3px;
  vertical-align: -2px;
  border-radius: 2px;
  background: var(--kiosk-cyan);
  animation: streamCursor 0.9s steps(2, start) infinite;
}

@keyframes streamCursor {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.15; }
}

.typing-dots {
  display: inline-flex;
  gap: 4px;
}

.typing-dots i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--kiosk-cyan);
  animation: dotBounce 1.1s infinite ease-in-out;
}

.typing-dots i:nth-child(2) { animation-delay: 0.16s; }
.typing-dots i:nth-child(3) { animation-delay: 0.32s; }

@keyframes dotBounce {
  0%, 80%, 100% { transform: scale(0.6); opacity: 0.4; }
  40% { transform: scale(1); opacity: 1; }
}

.chat-panel__input {
  display: flex;
  gap: 10px;
  padding: 12px 14px;
  background: rgba(7, 18, 44, 0.92);
  border-top: 1px solid rgba(56, 189, 248, 0.2);
}

.chat-panel__input input {
  flex: 1;
  min-height: 46px;
  border: 1.5px solid rgba(56, 189, 248, 0.3);
  background: rgba(14, 32, 74, 0.84);
  border-radius: 999px;
  padding: 0 18px;
  font-size: 15px;
  color: #ffffff;
  outline: none;
  caret-color: var(--kiosk-cyan);
}

.chat-panel__input input::placeholder {
  color: var(--kiosk-text-3);
}

.chat-panel__input input:focus {
  border-color: var(--kiosk-cyan);
}

.chat-panel__input button {
  min-height: 46px;
  padding: 0 22px;
  border: none;
  border-radius: 999px;
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  font-size: 15px;
  font-weight: 700;
  cursor: pointer;
}

.chat-panel__input button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
</style>
