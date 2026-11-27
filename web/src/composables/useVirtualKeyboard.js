import { onMounted, onUnmounted, ref } from 'vue'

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

  function syncViewport() {
    if (typeof window === 'undefined') return
    const vv = window.visualViewport
    if (!vv) {
      isKeyboardOpen.value = false
      keyboardOffset.value = 0
      return
    }
    const layoutHeight = Math.max(window.innerHeight || 0, baseHeight)
    const shrink = Math.max(0, Math.round(layoutHeight - vv.height))
    const open = shrink > 140
    isKeyboardOpen.value = open
    keyboardOffset.value = open ? shrink : 0
    if (!open && window.innerHeight > baseHeight) {
      baseHeight = window.innerHeight
    }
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
    syncViewport()
  })

  onUnmounted(() => {
    if (typeof window === 'undefined') return
    const vv = window.visualViewport
    if (vv) {
      vv.removeEventListener('resize', syncViewport)
      vv.removeEventListener('scroll', syncViewport)
    }
    window.removeEventListener('resize', syncViewport)
  })

  return { isKeyboardOpen, keyboardOffset }
}
