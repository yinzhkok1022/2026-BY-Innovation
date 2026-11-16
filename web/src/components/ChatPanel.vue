<script setup>
import { nextTick, ref, watch } from 'vue'
import { useChat } from '../stores/chat'

const chat = useChat()
const draft = ref('')
const listEl = ref(null)

async function scrollToBottom() {
  await nextTick()
  if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight
}

watch(() => chat.messages.length, scrollToBottom)
watch(() => chat.visible, (v) => { if (v) scrollToBottom() })

async function onSend() {
  const text = draft.value
  draft.value = ''
  await chat.send(text)
}
</script>

<template>
  <div v-if="chat.visible" class="chat-panel">
    <header class="chat-panel__head">
      <div>
        <h4>🤖 AI 导览助手</h4>
        <span v-if="chat.techId" class="chat-panel__context">话题: {{ chat.techName }}</span>
      </div>
      <div class="chat-panel__head-actions">
        <button class="chat-panel__icon-btn" title="清空会话" @click="chat.resetConversation()">⟳</button>
        <button class="chat-panel__icon-btn" title="收起" @click="chat.closePanel()">✕</button>
      </div>
    </header>

    <div ref="listEl" class="chat-panel__list">
      <p v-if="chat.messages.length === 0" class="chat-panel__hint">
        你好!可以问我某个技术解决什么问题、适用什么场景,或该去哪个展台找谁交流~
      </p>
      <div
        v-for="(msg, i) in chat.messages"
        :key="i"
        :class="[
          'chat-bubble',
          msg.role === 'user' ? 'chat-bubble--user' : '',
          msg.role === 'notice' ? 'chat-bubble--notice' : '',
        ]"
      >
        {{ msg.content }}
      </div>
      <div v-if="chat.sending" class="chat-bubble chat-bubble--assistant chat-bubble--pending">正在输入…</div>
    </div>

    <form class="chat-panel__input" @submit.prevent="onSend">
      <input
        v-model="draft"
        type="text"
        placeholder="输入你的问题…"
        :disabled="chat.sending"
      />
      <button type="submit" :disabled="chat.sending || !draft.trim()">发送</button>
    </form>
  </div>
</template>

<style scoped>
.chat-panel {
  position: fixed;
  right: 28px;
  bottom: 28px;
  /* 窄屏 / 高 DPI 缩放下不溢出视口 */
  width: min(360px, calc(100vw - 32px));
  height: 480px;
  display: flex;
  flex-direction: column;
  background: var(--card);
  border-radius: 16px;
  box-shadow: 0 12px 40px rgba(10, 20, 70, 0.45);
  overflow: hidden;
  z-index: 100;
}

@media (max-width: 720px) {
  .chat-panel {
    right: 16px;
    bottom: 16px;
    height: min(480px, calc(100vh - 32px));
  }
}

.chat-panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  background: linear-gradient(90deg, var(--primary), var(--accent));
  color: #fff;
}

.chat-panel__head h4 {
  font-size: 15px;
}

.chat-panel__context {
  font-size: 12px;
  opacity: 0.9;
}

.chat-panel__head-actions {
  display: flex;
  gap: 6px;
}

.chat-panel__icon-btn {
  border: none;
  background: rgba(255, 255, 255, 0.2);
  color: #fff;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  cursor: pointer;
}

.chat-panel__list {
  flex: 1;
  overflow-y: auto;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  background: #f4f6ff;
}

.chat-panel__hint {
  font-size: 13px;
  color: #7a85a8;
  text-align: center;
  padding: 20px 10px;
}

.chat-bubble {
  max-width: 82%;
  padding: 10px 14px;
  border-radius: 14px;
  font-size: 14px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

.chat-bubble--user {
  align-self: flex-end;
  background: linear-gradient(90deg, var(--primary), var(--accent));
  color: #fff;
}

.chat-bubble--assistant {
  align-self: flex-start;
  background: #ffffff;
  color: #4a5580;
  border: 1px solid #e3e8fb;
}

.chat-bubble--notice {
  align-self: center;
  background: transparent;
  color: #9aa4c8;
  font-size: 12px;
  padding: 2px;
}

.chat-bubble--pending {
  color: #9aa4c8;
}

.chat-panel__input {
  display: flex;
  gap: 8px;
  padding: 12px;
  background: #ffffff;
  border-top: 1px solid #e8ecfb;
}

.chat-panel__input input {
  flex: 1;
  border: 1px solid #dde3f5;
  border-radius: 999px;
  padding: 9px 14px;
  font-size: 14px;
  outline: none;
}

.chat-panel__input input:focus {
  border-color: #7b5cff;
}

.chat-panel__input button {
  border: none;
  border-radius: 999px;
  padding: 9px 18px;
  background: linear-gradient(90deg, var(--primary), var(--accent));
  color: #fff;
  font-size: 14px;
  cursor: pointer;
}

.chat-panel__input button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
