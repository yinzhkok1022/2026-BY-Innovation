import { onMounted, onUnmounted, ref } from 'vue'

const NON_TEXT_INPUT_TYPES = new Set([
  'button',
  'checkbox',
  'color',
  'file',
  'hidden',
  'image',
  'radio',
  'range',
  'reset',
  'submit',
])

function isTextInputFocused() {
  if (typeof document === 'undefined') return false
  const el = document.activeElement
  if (!el) return false
  if (el.tagName === 'TEXTAREA') return !el.disabled && !el.readOnly
  if (el.tagName === 'INPUT') {
    const type = String(el.type || 'text').toLowerCase()
    return !NON_TEXT_INPUT_TYPES.has(type) && !el.disabled && !el.readOnly
  }
  return Boolean(el.isContentEditable)
}

/**
 * 监听屏幕虚拟键盘 / Windows 触摸手写输入板弹起状态。
 *
 * 当系统软键盘占去屏幕下半区(visualViewport 高度较窗口高度收缩超过 140px)时,
 * 返回 isKeyboardOpen=true,供大屏布局自动切换为紧凑聚焦态,
 * 确保手写输入框与「一键匹配」主按钮始终停留在可见上半区不被遮挡。
 */
export function useVirtualKeyboard() {
  const isKeyboardOpen = ref(false)
  const keyboardOffset = ref(0)

  let baseHeight = 0
  let syncTimer = null

  function syncViewport() {
    if (typeof window === 'undefined') return
    const vv = window.visualViewport
    if (!vv) {
      isKeyboardOpen.value = false
      keyboardOffset.value = 0
      return
    }
    const innerH = window.innerHeight || 0
    const focusedInput = isTextInputFocused()
    // 窗口变大，或非聚焦输入态下桌面窗口缩小且 visualViewport 与窗口一致时，同步更新基准高度
    if (innerH > baseHeight || (!focusedInput && Math.abs(innerH - vv.height) <= 140)) {
      baseHeight = innerH
    }
    const layoutHeight = Math.max(innerH, baseHeight)
    const shrink = Math.max(0, Math.round(layoutHeight - vv.height))
    const open = shrink > 140
    isKeyboardOpen.value = open
    keyboardOffset.value = open ? shrink : 0
  }

  function scheduleSync() {
    if (syncTimer) clearTimeout(syncTimer)
    syncTimer = setTimeout(() => {
      syncTimer = null
      syncViewport()
    }, 0)
  }

  onMounted(() => {
    if (typeof window === 'undefined') return
    baseHeight = window.innerHeight || 0
    const vv = window.visualViewport
    if (vv) {
      vv.addEventListener('resize', syncViewport)
      vv.addEventListener('scroll', syncViewport)
    }
    window.addEventListener('resize', syncViewport)
    window.addEventListener('focusin', scheduleSync)
    window.addEventListener('focusout', scheduleSync)
    syncViewport()
  })

  onUnmounted(() => {
    if (syncTimer) {
      clearTimeout(syncTimer)
      syncTimer = null
    }
    if (typeof window === 'undefined') return
    const vv = window.visualViewport
    if (vv) {
      vv.removeEventListener('resize', syncViewport)
      vv.removeEventListener('scroll', syncViewport)
    }
    window.removeEventListener('resize', syncViewport)
    window.removeEventListener('focusin', scheduleSync)
    window.removeEventListener('focusout', scheduleSync)
  })

  return { isKeyboardOpen, keyboardOffset }
}
