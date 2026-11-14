import { describe, it, expect, beforeEach } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useFavorites } from '../../stores/favorites'

describe('favorites', () => {
  beforeEach(() => { localStorage.clear(); setActivePinia(createPinia()) })
  it('toggle 加与去', () => {
    const f = useFavorites()
    f.toggle('T001'); expect(f.has('T001')).toBe(true)
    f.toggle('T001'); expect(f.has('T001')).toBe(false)
  })
  it('刷新后仍在', () => {
    const f = useFavorites(); f.toggle('T001')
    setActivePinia(createPinia())           // 模拟重新初始化
    expect(useFavorites().has('T001')).toBe(true)
  })
})
