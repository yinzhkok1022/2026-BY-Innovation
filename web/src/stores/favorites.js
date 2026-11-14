import { defineStore } from 'pinia'
import { ref } from 'vue'

const STORAGE_KEY = 'innovation-favorites'

function readIds() {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]')
    return Array.isArray(parsed) ? parsed.filter((x) => typeof x === 'string') : []
  } catch {
    return []
  }
}

export const useFavorites = defineStore('favorites', () => {
  const ids = ref(readIds())

  function persist() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(ids.value))
    } catch {
      /* 存储不可用时静默降级为内存态 */
    }
  }

  function has(id) {
    return ids.value.includes(id)
  }

  function toggle(id) {
    const index = ids.value.indexOf(id)
    if (index >= 0) {
      ids.value.splice(index, 1)
    } else {
      ids.value.push(id)
    }
    persist()
  }

  return { ids, has, toggle }
})
