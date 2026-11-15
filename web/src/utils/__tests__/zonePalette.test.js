import { describe, it, expect } from 'vitest'
import { ZONE_PALETTE, zonesFrom, zoneColor } from '../zonePalette'

describe('zonePalette(两处地图共用的分区配色)', () => {
  it('调色板为 6 色', () => {
    expect(ZONE_PALETTE).toHaveLength(6)
    ZONE_PALETTE.forEach((color) => expect(color).toMatch(/^#[0-9a-f]{6}$/i))
  })

  it('按首次出现顺序去重分区并分配颜色', () => {
    const booths = [
      { id: 'A12', zone: 'AI技术区' },
      { id: 'B03', zone: 'AI技术区' },
      { id: 'C07', zone: '能源技术区' },
    ]
    expect(zonesFrom(booths)).toEqual([
      { zone: 'AI技术区', color: ZONE_PALETTE[0] },
      { zone: '能源技术区', color: ZONE_PALETTE[1] },
    ])
  })

  it('分区数超过调色板时颜色循环', () => {
    const booths = Array.from({ length: 7 }, (_, i) => ({ id: `B${i}`, zone: `Z${i}` }))
    const zones = zonesFrom(booths)
    expect(zones[6].color).toBe(ZONE_PALETTE[0])
  })

  it('zoneColor 命中返回分区色,未知分区回退首色', () => {
    const booths = [{ id: 'A12', zone: 'AI技术区' }]
    expect(zoneColor(booths, 'AI技术区')).toBe(ZONE_PALETTE[0])
    expect(zoneColor(booths, '不存在的分区')).toBe('#4c6fff')
  })
})
