import { defineStore } from 'pinia'
import { ref } from 'vue'
import { chat } from '../api/chat'

export const useChat = defineStore('chat', () => {
  const visible = ref(false)
  const messages = ref([]) // {role: 'user'|'assistant'|'notice', content}
  const techId = ref(null)
  const techName = ref('')
  const sending = ref(false)

  function openPanel({ id = null, name = '' } = {}) {
    if (id && id !== techId.value && messages.value.length > 0) {
      messages.value.push({ role: 'notice', content: '已切换话题上下文' })
    }
    if (id !== undefined) techId.value = id
    techName.value = name
    visible.value = true
  }

  function closePanel() {
    visible.value = false
  }

  function resetConversation() {
    messages.value = []
  }

  async function send(text) {
    const content = text.trim()
    if (!content || sending.value) return
    messages.value.push({ role: 'user', content })
    sending.value = true
    try {
      // 只把 user/assistant 消息交给后端,本地 notice 不参与请求
      const history = messages.value
        .filter((m) => m.role === 'user' || m.role === 'assistant')
        .slice(-20)
        .map((m) => ({ role: m.role, content: m.content }))
      const result = await chat(history, techId.value)
      messages.value.push({ role: 'assistant', content: result.reply })
    } catch (err) {
      messages.value.push({ role: 'assistant', content: '抱歉,对话服务暂时不可用,请稍后重试。' })
    } finally {
      sending.value = false
    }
  }

  return { visible, messages, techId, techName, sending, openPanel, closePanel, resetConversation, send }
})
