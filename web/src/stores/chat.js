import { defineStore } from 'pinia'
import { ref } from 'vue'
import { chat } from '../api/chat'

// 本地消息上限:防止长会话内存单调增长(后端每次也只取最近 20 条)
const MAX_LOCAL_MESSAGES = 200
// 发往后端的单条历史消息最大长度(低于后端 4000 上限,防止长回复触发后续请求 422)
const MAX_HISTORY_CONTENT_CHARS = 3800

function truncateHistoryContent(text) {
  const value = String(text || '')
  if (value.length <= MAX_HISTORY_CONTENT_CHARS) return value
  return `${value.slice(0, MAX_HISTORY_CONTENT_CHARS - 1)}…`
}

export const useChat = defineStore('chat', () => {
  const visible = ref(false)
  const messages = ref([]) // {role: 'user'|'assistant'|'notice', content}
  const techId = ref(null)
  const techName = ref('')
  const sending = ref(false)

  // 会话代数:清空/切换话题后,仍在途的旧请求回包一律丢弃
  let conversationSeq = 0

  function pushMessage(message) {
    messages.value.push(message)
    if (messages.value.length > MAX_LOCAL_MESSAGES) {
      messages.value = messages.value.slice(-MAX_LOCAL_MESSAGES)
    }
  }

  function openPanel({ id = null, name = '' } = {}) {
    if (id !== techId.value) {
      conversationSeq += 1 // 切换话题后,旧话题仍在途的回包一律丢弃
      sending.value = false
      if (id && messages.value.length > 0) {
        pushMessage({ role: 'notice', content: '已切换话题上下文' })
      }
    }
    techId.value = id
    techName.value = name
    visible.value = true
  }

  function closePanel() {
    visible.value = false
  }

  function resetConversation() {
    conversationSeq += 1 // 在途请求的回包不再写入新会话
    sending.value = false
    messages.value = []
  }

  async function send(text) {
    const content = text.trim()
    if (!content || sending.value) return
    const seq = conversationSeq
    pushMessage({ role: 'user', content })
    sending.value = true
    try {
      // 只把 user/assistant 消息交给后端,本地 notice(含失败提示)不参与请求,并截断单条超长内容防 422
      const history = messages.value
        .filter((m) => m.role === 'user' || m.role === 'assistant')
        .slice(-20)
        .map((m) => ({ role: m.role, content: truncateHistoryContent(m.content) }))
      const result = await chat(history, techId.value)
      if (seq !== conversationSeq) return // 会话已被清空/切换,丢弃旧回包
      pushMessage({ role: 'assistant', content: result.reply })
    } catch (err) {
      if (seq !== conversationSeq) return
      pushMessage({ role: 'notice', content: err.message || '抱歉,对话服务暂时不可用,请稍后重试。' })
    } finally {
      if (seq === conversationSeq) sending.value = false
    }
  }

  return { visible, messages, techId, techName, sending, openPanel, closePanel, resetConversation, send }
})
