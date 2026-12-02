import { defineStore } from 'pinia'
import { ref } from 'vue'
import { chatStream } from '../api/chat'
import { isAbortError } from '../api/client'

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
  const streamingContent = ref('')

  // 会话代数:清空/切换话题后,仍在途的旧请求回包一律丢弃
  let conversationSeq = 0
  let activeController = null

  function abortActiveStream() {
    if (activeController) {
      activeController.abort()
      activeController = null
    }
  }

  function pushMessage(message) {
    messages.value.push(message)
    if (messages.value.length > MAX_LOCAL_MESSAGES) {
      messages.value = messages.value.slice(-MAX_LOCAL_MESSAGES)
    }
  }

  function openPanel({ id = null, name = '' } = {}) {
    if (id !== techId.value) {
      abortActiveStream()
      conversationSeq += 1 // 切换话题后,旧话题仍在途的回包一律丢弃
      sending.value = false
      streamingContent.value = ''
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
    abortActiveStream()
    conversationSeq += 1 // 在途请求的回包不再写入新会话
    sending.value = false
    streamingContent.value = ''
    messages.value = []
  }

  async function send(text) {
    const content = text.trim()
    if (!content || sending.value) return
    const seq = conversationSeq
    abortActiveStream()
    const controller = new AbortController()
    activeController = controller

    pushMessage({ role: 'user', content })
    // 只把 user/assistant 消息交给后端,本地 notice(含失败提示)不参与请求,并截断单条超长内容防 422
    const history = messages.value
      .filter((m) => m.role === 'user' || m.role === 'assistant')
      .slice(-20)
      .map((m) => ({ role: m.role, content: truncateHistoryContent(m.content) }))

    sending.value = true
    streamingContent.value = ''
    let assistantMsg = null

    try {
      await chatStream(history, techId.value, {
        signal: controller.signal,
        onDelta(chunk) {
          if (seq !== conversationSeq || !chunk) return
          streamingContent.value += chunk
          if (!assistantMsg) {
            pushMessage({ role: 'assistant', content: chunk })
            assistantMsg = messages.value[messages.value.length - 1]
          } else {
            assistantMsg.content += chunk
          }
        },
        onDone(data) {
          if (seq !== conversationSeq) return
          const finalReply = data && typeof data.reply === 'string' ? data.reply : streamingContent.value
          if (assistantMsg) {
            assistantMsg.content = finalReply
          } else {
            pushMessage({ role: 'assistant', content: finalReply })
            assistantMsg = messages.value[messages.value.length - 1]
          }
          streamingContent.value = finalReply
        },
      })
    } catch (err) {
      if (seq !== conversationSeq || isAbortError(err) || controller.signal.aborted) return
      if (assistantMsg && !assistantMsg.content.trim()) {
        const idx = messages.value.indexOf(assistantMsg)
        if (idx >= 0) messages.value.splice(idx, 1)
        assistantMsg = null
      }
      pushMessage({
        role: 'notice',
        content: assistantMsg
          ? '回复传输中断，以上为已接收内容。'
          : err.message || '抱歉,对话服务暂时不可用,请稍后重试。',
      })
    } finally {
      if (activeController === controller) activeController = null
      if (seq === conversationSeq) {
        sending.value = false
        streamingContent.value = ''
      }
    }
  }

  return {
    visible,
    messages,
    techId,
    techName,
    sending,
    streamingContent,
    openPanel,
    closePanel,
    resetConversation,
    send,
  }
})
