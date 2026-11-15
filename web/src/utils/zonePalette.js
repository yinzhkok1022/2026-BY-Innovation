/**
 * 展台地图分区配色 —— BoothMapView(地图页)与 BoothMiniMap(首页迷你地图)
 * 的唯一颜色来源:按分区首次出现顺序取色,超出调色板长度后循环。
 */

export const ZONE_PALETTE = ['#4c6fff', '#7b5cff', '#22c3ee', '#2fbf71', '#f59e0b', '#ef6c9a']

/** 默认兜底色(与调色板首色一致) */
const FALLBACK_COLOR = '#4c6fff'

/** 由展台列表推导分区色表:去重(保序)+ 轮转取色 */
export function zonesFrom(booths) {
  const seen = []
  for (const booth of booths) {
    if (!seen.includes(booth.zone)) seen.push(booth.zone)
  }
  return seen.map((zone, index) => ({ zone, color: ZONE_PALETTE[index % ZONE_PALETTE.length] }))
}

/** 查询某分区颜色;未知分区回退首色 */
export function zoneColor(booths, zone) {
  const found = zonesFrom(booths).find((item) => item.zone === zone)
  return found ? found.color : FALLBACK_COLOR
}
