<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { commitImport, revalidatePptCard, validatePpt } from '../../api/admin'
import { fetchBooths, fetchTechs } from '../../api'
import AppIcon from '../../components/AppIcon.vue'
import { AI_STACK_SUB_ZONES, AI_STACK_ZONE, MAIN_ZONES } from '../../utils/zonePalette'

// 与 importer.py REQUIRED['tech'] 一致的必填字段(中文提示名)
const REQUIRED_FIELDS = [
  ['id', '技术编号'],
  ['name', '技术名称'],
  ['department', '所属部门'],
  ['field', '技术领域'],
  ['summary', '技术简介'],
  ['onsite_experts', '现场专家'],
  ['booth_id', '展台编号'],
]

function hasValidRequiredValue(key, raw) {
  const text = String(raw || '').trim()
  if (!text) return false
  if (key === 'onsite_experts') {
    return text.split(/[、，,/;；\n]+/).some((part) => part.trim().length > 0)
  }
  return true
}

const PPT_DETAIL_KEYS = ['core_tech', 'scenarios', 'advantages', 'cases']
const MERGE_APPEND_KEYS = ['summary', 'problems', 'core_tech', 'scenarios', 'advantages', 'cases']
const MERGE_FILL_KEYS = ['id', 'name', 'department', 'field', 'booth_id', 'zone', 'sub_zone', 'contributor', 'onsite_experts']
const MAX_CARD_MEDIA = 12

const cards = ref([])
const booths = ref([])
const techs = ref([])
const splitMode = ref('auto')
const uploadingCount = ref(0)
const uploading = computed(() => uploadingCount.value > 0)
const committing = ref(false)
const commitResult = ref(null)
let uploadQueue = Promise.resolve()
let unmounted = false
let nextCardUid = 1

const techById = computed(() => Object.fromEntries(techs.value.map((t) => [t.id, t])))
const validCards = computed(() => cards.value.filter(cardValid))

function targetTech(card) {
  return card.mode === 'enrich' ? techById.value[card.targetTechId] || null : null
}

function applyServerValidation(card, row) {
  card.serverErrors = Array.isArray(row?.blocking_errors)
    ? row.blocking_errors
    : (row?.status === 'error' ? (row.errors || []) : [])
  card.serverWarnings = Array.isArray(row?.warnings)
    ? row.warnings
    : (row?.status === 'warning' ? (row.errors || []) : [])
}

function cardErrors(card) {
  const localErrors = []
  const id = String(card.fields.id || '').trim()

  if (card.mode === 'enrich') {
    if (!id) {
      localErrors.push('请选择要补充的已有技术成果')
    }
  } else {
    const missing = REQUIRED_FIELDS.filter(([key]) => !hasValidRequiredValue(key, card.fields[key]))
      .map(([, label]) => label)
    if (missing.length) {
      localErrors.push(`必填字段缺失: ${missing.join('、')}`)
    }
    if (card.fields.zone === AI_STACK_ZONE && !String(card.fields.sub_zone || '').trim()) {
      localErrors.push(`展区为「${AI_STACK_ZONE}」时必须选择展区分类（${AI_STACK_SUB_ZONES.join(' / ')}）`)
    }
  }

  if (id && cards.value.filter((c) => String(c.fields.id || '').trim() === id).length > 1) {
    localErrors.push(`编号「${id}」与本批次其他卡片重复`)
  }
  const isAiSubZoneMissingError = (msg) =>
    msg.startsWith(`展区为「${AI_STACK_ZONE}」时必须`) && msg.includes('展区分类')
  const serverBlocking = (card.serverErrors || []).filter(
    (msg) => !msg.startsWith('必填字段缺失') && !isAiSubZoneMissingError(msg),
  )
  return [...new Set([...localErrors, ...serverBlocking])]
}

function cardValid(card) {
  return cardErrors(card).length === 0
}

function cancelCardRevalidate(card) {
  clearTimeout(card._timer)
  card._timer = null
  card._seq += 1
}

async function runRevalidateNow(card) {
  cancelCardRevalidate(card)
  const seq = card._seq
  try {
    const { row } = await revalidatePptCard(card.fields, card.mode)
    if (card._seq !== seq) return
    applyServerValidation(card, row)
  } catch {
    // 不打断编辑,确认导入时再次强校验
  }
}

function onCardEdit(card) {
  card.serverErrors = []
  cancelCardRevalidate(card)
  const seq = card._seq
  card._timer = setTimeout(async () => {
    try {
      const { row } = await revalidatePptCard(card.fields, card.mode)
      if (card._seq !== seq) return
      applyServerValidation(card, row)
    } catch {
      // 后台防抖校验失败不打断输入,点击确认导入时会再次强校验并给出提示
    }
  }, 250)
}

function applyTargetTech(card, techId) {
  card.targetTechId = techId || ''
  const target = techById.value[card.targetTechId] || null
  if (!target) {
    card.fields.id = ''
    return
  }
  card.fields.id = target.id
  card.fields.name = target.name || card.pptFields.name || ''
  card.fields.department = target.department || card.pptFields.department || ''
  card.fields.field = target.field || card.pptFields.field || ''
  card.fields.booth_id = target.booth_id || card.pptFields.booth_id || ''
  card.fields.contributor = target.contributor || card.pptFields.contributor || ''
  card.fields.onsite_experts = target.onsite_experts || card.pptFields.onsite_experts || ''
  card.fields.summary = target.summary || card.pptFields.summary || ''
  card.fields.problems = target.problems || card.pptFields.problems || ''
  for (const key of PPT_DETAIL_KEYS) {
    card.fields[key] = card.pptFields[key] || target[key] || ''
  }
  card.keepExistingMedia = card.images.length === 0
}

function onModeChange(card, newMode) {
  card.mode = newMode
  card.serverErrors = []
  card.serverWarnings = []
  if (newMode === 'enrich') {
    const fallbackId = card.targetTechId || card.match?.tech_id || ''
    applyTargetTech(card, fallbackId)
  } else {
    const prevTargetId = card.targetTechId
    card.fields = { ...card.pptFields }
    card.zoneManuallyEdited = false
    if (prevTargetId && card.fields.id === prevTargetId) {
      card.fields.id = ''
    }
    card.keepExistingMedia = false
  }
  runRevalidateNow(card)
}

function onTargetChange(card, techId) {
  applyTargetTech(card, techId)
  runRevalidateNow(card)
}

function adoptPptField(card, key) {
  if (!card.pptFields[key]) return
  card.fields[key] = card.pptFields[key]
  onCardEdit(card)
}

function showPptDraft(card, key) {
  if (card.mode !== 'enrich') return false
  const draft = String(card.pptFields?.[key] || '').trim()
  if (!draft) return false
  return draft !== String(card.fields?.[key] || '').trim()
}

function buildCardFromItem(fileName, item) {
  const match = item.match || null
  const hasMatchInLib = Boolean(match && techById.value[match.tech_id])
  const initialMode = match ? 'enrich' : 'create'
  const pptFields = { ...(item.fields || {}) }
  const images = (item.images || []).map((img) => ({
    ...img,
    selected: true,
  }))
  const sourceType = item.meta?.source_type || (fileName.toLowerCase().endsWith('.pdf') ? 'pdf' : 'pptx')
  const card = {
    uid: nextCardUid++,
    fileName,
    sourceType,
    pageRange: item.page_range || item.meta?.page_range || '',
    mode: initialMode,
    targetTechId: match?.tech_id || '',
    match,
    pptFields,
    fields: { ...pptFields },
    zoneManuallyEdited: false,
    images,
    keepExistingMedia: images.length === 0,
    serverErrors: [],
    serverWarnings: [],
    meta: item.meta || null,
    _timer: null,
    _seq: 0,
  }
  if (initialMode === 'enrich' && hasMatchInLib) {
    applyTargetTech(card, match.tech_id)
  } else if (initialMode === 'enrich' && match) {
    card.fields.id = match.tech_id
  }
  applyServerValidation(card, item.row)
  return card
}

function doUpload({ file }) {
  uploadingCount.value += 1
  commitResult.value = null
  const modeAtUpload = splitMode.value
  const task = uploadQueue.then(async () => {
    try {
      if (unmounted) return
      const result = await validatePpt(file, modeAtUpload)
      if (unmounted) return
      const rawItems = Array.isArray(result.items) && result.items.length
        ? result.items
        : [result]
      const newCards = rawItems.map((item) => buildCardFromItem(file.name, item))
      cards.value.push(...newCards)
      if (newCards.length > 1) {
        ElMessage.success(`${file.name} 已自动拆分为 ${newCards.length} 项技术成果卡片`)
      }
    } catch (err) {
      if (!unmounted) {
        ElMessage.error(`${file.name}: ${err.message || '解析失败'}`)
      }
    } finally {
      uploadingCount.value = Math.max(0, uploadingCount.value - 1)
    }
  })
  uploadQueue = task.catch(() => {})
  return task
}

function visionBadge(meta) {
  if (!meta) return null
  if (meta.mode === 'vision_llm') {
    return { type: 'success', text: `视觉识图 · 已解析 ${meta.image_count} 张图` }
  }
  if (meta.image_count > 0 && meta.mode === 'mock_rule') {
    return { type: 'info', text: `离线规则 · 含 ${meta.image_count} 张图` }
  }
  if (meta.image_count > 0) {
    const hint = meta.vision_configured ? '视觉模型异常已回落文本' : '未配视觉模型,仅解析文本'
    return { type: 'warning', text: `含 ${meta.image_count} 张图(${hint})` }
  }
  return null
}

function queryBooths(query, cb) {
  const q = String(query || '').trim().toLowerCase()
  const items = booths.value
    .filter((b) => !q || b.id.toLowerCase().includes(q) || (b.name || '').toLowerCase().includes(q))
    .map((b) => ({ value: b.id, name: b.name, zone: b.zone, sub_zone: b.sub_zone }))
  cb(items)
}

function onBoothSelect(card, item) {
  if (item?.zone && (!card.zoneManuallyEdited || !card.fields.zone)) {
    card.fields.zone = item.zone
    card.fields.sub_zone = item.zone === AI_STACK_ZONE ? (item.sub_zone || '') : ''
    card.zoneManuallyEdited = false
  }
  onCardEdit(card)
}

function onZoneChange(card) {
  if (card.fields.zone !== AI_STACK_ZONE) {
    card.fields.sub_zone = ''
  }
  card.zoneManuallyEdited = Boolean(card.fields.zone)
  onCardEdit(card)
}

function onSubZoneChange(card) {
  if (card.fields.sub_zone) {
    card.zoneManuallyEdited = true
  }
  onCardEdit(card)
}

function appendUniqueText(base, extra) {
  const b = String(base || '').trim()
  const e = String(extra || '').trim()
  if (!e) return b
  if (!b) return e
  if (b.includes(e)) return b
  return `${b}；${e}`
}

function mergePageRangeText(prevRange, currRange) {
  const a = String(prevRange || '').trim()
  const b = String(currRange || '').trim()
  if (!a) return b
  if (!b) return a
  const parseSpan = (text) => {
    const m = text.match(/^第\s*(\d+)(?:\s*-\s*(\d+))?\s*页$/)
    if (!m) return null
    const start = Number(m[1])
    const end = m[2] ? Number(m[2]) : start
    return { start, end }
  }
  const s1 = parseSpan(a)
  const s2 = parseSpan(b)
  if (s1 && s2 && s2.start <= s1.end + 1 && s2.end >= s1.start) {
    const start = Math.min(s1.start, s2.start)
    const end = Math.max(s1.end, s2.end)
    return start === end ? `第 ${start} 页` : `第 ${start}-${end} 页`
  }
  return `${a}、${b}`
}

function mergeCardIntoPrevious(index) {
  if (index <= 0 || index >= cards.value.length) return
  const prev = cards.value[index - 1]
  const curr = cards.value[index]

  for (const key of MERGE_APPEND_KEYS) {
    prev.pptFields[key] = appendUniqueText(prev.pptFields[key], curr.pptFields[key])
    prev.fields[key] = appendUniqueText(prev.fields[key], curr.fields[key])
  }
  for (const key of MERGE_FILL_KEYS) {
    if (!String(prev.pptFields[key] || '').trim() && String(curr.pptFields[key] || '').trim()) {
      prev.pptFields[key] = curr.pptFields[key]
    }
    if (!String(prev.fields[key] || '').trim() && String(curr.fields[key] || '').trim()) {
      prev.fields[key] = curr.fields[key]
    }
  }

  const prevHadImages = prev.images.length > 0
  const seenKeys = new Set(prev.images.map((img) => `${img.staging_id}/${img.filename}`))
  for (const img of curr.images) {
    if (prev.images.length >= MAX_CARD_MEDIA) break
    const key = `${img.staging_id}/${img.filename}`
    if (seenKeys.has(key)) continue
    seenKeys.add(key)
    prev.images.push({ ...img })
  }
  if (!prevHadImages && prev.images.length > 0 && prev.keepExistingMedia) {
    prev.keepExistingMedia = false
  }

  prev.pageRange = mergePageRangeText(prev.pageRange, curr.pageRange)
  if (prev.meta) {
    prev.meta = {
      ...prev.meta,
      image_count: prev.images.length,
      page_range: prev.pageRange,
    }
  }

  cancelCardRevalidate(curr)
  cards.value.splice(index, 1)
  runRevalidateNow(prev)
  ElMessage.success(`已将「${curr.pageRange || curr.fileName}」合并到上一张卡片`)
}

function removeCard(index) {
  const [removed] = cards.value.splice(index, 1)
  if (removed) cancelCardRevalidate(removed)
}

function buildMediaPayload(card) {
  if (card.mode === 'enrich' && card.keepExistingMedia) {
    return null
  }
  return card.images
    .filter((img) => img.selected)
    .map((img) => ({
      staging_id: img.staging_id,
      filename: img.filename,
      slide_no: img.slide_no || 0,
      slide_title: img.slide_title || '',
      caption: img.caption || '',
    }))
}

async function onCommit() {
  committing.value = true
  try {
    for (const card of cards.value) {
      cancelCardRevalidate(card)
    }
    const results = await Promise.all(
      validCards.value.map(async (card) => {
        const { row } = await revalidatePptCard(card.fields, card.mode)
        return { card, row }
      }),
    )
    for (const { card, row } of results) {
      applyServerValidation(card, row)
    }
    const committable = results.filter(({ row }) => row.status !== 'error')
    if (!committable.length) {
      ElMessage.warning('没有通过服务端校验的卡片,请修正标记的问题后重试')
      return
    }
    const rows = committable.map(({ card }, index) => ({
      row_id: index + 1,
      sheet: 'tech',
      status: 'ok',
      mode: card.mode,
      errors: [],
      data: { ...card.fields },
      media: buildMediaPayload(card),
    }))
    commitResult.value = await commitImport(rows)
    const committedSet = new Set(committable.map(({ card }) => card))
    cards.value = cards.value.filter((c) => !committedSet.has(c))
    const [latestBooths, latestTechs] = await Promise.all([fetchBooths(), fetchTechs()])
    booths.value = latestBooths
    techs.value = latestTechs
    ElMessage.success('知识库已更新,前台即可搜索到新成果')
  } catch (err) {
    ElMessage.error(err.message || '导入失败')
  } finally {
    committing.value = false
  }
}

onMounted(async () => {
  try {
    const [boothList, techList] = await Promise.all([fetchBooths(), fetchTechs()])
    booths.value = boothList
    techs.value = techList
  } catch (err) {
    ElMessage.error(err?.message || '展台与成果列表加载失败，请稍后重试')
  }
})

onBeforeUnmount(() => {
  unmounted = true
  for (const card of cards.value) {
    cancelCardRevalidate(card)
  }
})
</script>

<template>
  <div class="ppt-import-page">
    <header class="admin-header">
      <h1>PPT / PDF 导入 · 富媒体补充与新建</h1>
      <div class="admin-header__links">
        <router-link to="/admin/llm" class="admin-header__link">大模型/视觉配置</router-link>
        <router-link to="/admin/import" class="admin-header__link">Excel 导入</router-link>
        <router-link to="/admin" class="admin-header__link">← 管理后台</router-link>
      </div>
    </header>

    <el-card shadow="never" class="ppt-import-step">
      <template #header>
        ① 上传 PPT 或 PDF（.pptx / .pdf 均支持单成果、合集及“一页一项技术”拆分，可批量拖入）
      </template>
      <div class="ppt-import-page__split-bar">
        <span class="ppt-import-page__split-label">拆分方式：</span>
        <el-radio-group v-model="splitMode" size="small" data-testid="ppt-split-mode-group">
          <el-radio-button value="auto">自动识别</el-radio-button>
          <el-radio-button value="per_page">每页一项技术</el-radio-button>
          <el-radio-button value="single">整份为一项</el-radio-button>
        </el-radio-group>
        <span class="ppt-import-page__split-tip">
          {{
            splitMode === 'per_page'
              ? '按单页逐项拆分（自动跳过总封面、目录、致谢页与空白页）'
              : splitMode === 'single'
                ? '整份文件合并解析为 1 项技术成果'
                : '自动判断单成果或合集（支持按编号、一页一卡、部门页及已有成果库标题自动拆分）'
          }}
        </span>
      </div>
      <el-upload
        drag
        multiple
        accept=".pptx,.pdf"
        :show-file-list="false"
        :http-request="doUpload"
      >
        <div class="ppt-import-page__upload-icon">
          <AppIcon name="file" :size="36" />
        </div>
        <div class="el-upload__text">
          拖拽文件到此处,或<em>点击选择 .pptx / .pdf 文件</em>({{ uploading ? (uploadingCount > 1 ? `解析中（队列剩余 ${uploadingCount} 个）…` : '解析中…') : '自动识别内容、匹配已有成果并提取图示' }})
        </div>
      </el-upload>
    </el-card>

    <el-card v-if="cards.length" shadow="never" class="ppt-import-step">
      <template #header>
        ② 确认关联目标、文字细节与展示图示(已有成果保留 Excel 台账,仅补充技术细节与图片)
      </template>

      <div v-for="(card, index) in cards" :key="card.uid" class="ppt-card">
        <div class="ppt-card__head">
          <span class="ppt-card__file">
            {{ card.fileName }}<template v-if="card.pageRange"> · {{ card.pageRange }}</template>
          </span>
          <el-tag :type="cardValid(card) ? 'success' : 'danger'" size="small">
            {{ cardValid(card) ? '可导入' : '待补全' }}
          </el-tag>
          <el-tag
            v-if="visionBadge(card.meta)"
            :type="visionBadge(card.meta).type"
            size="small"
            effect="plain"
          >
            {{ visionBadge(card.meta).text }}
          </el-tag>
          <el-tag
            v-if="card.match && card.mode === 'enrich'"
            type="success"
            size="small"
            effect="light"
          >
            自动关联 · {{ card.match.reason }}
          </el-tag>
          <div class="ppt-card__head-actions">
            <el-button
              v-if="index > 0"
              link
              type="primary"
              size="small"
              data-testid="merge-prev-card-btn"
              @click="mergeCardIntoPrevious(index)"
            >
              合并到上一张
            </el-button>
            <el-button link type="danger" size="small" @click="removeCard(index)">
              移除
            </el-button>
          </div>
        </div>

        <div class="ppt-card__mode-bar">
          <el-radio-group
            :model-value="card.mode"
            size="small"
            @update:model-value="(val) => onModeChange(card, val)"
          >
            <el-radio-button value="enrich">补充已有成果</el-radio-button>
            <el-radio-button value="create">新建成果</el-radio-button>
          </el-radio-group>

          <el-select
            v-if="card.mode === 'enrich'"
            :model-value="card.targetTechId"
            filterable
            placeholder="选择要补充的已有技术成果"
            class="ppt-card__target-select"
            size="small"
            @change="(val) => onTargetChange(card, val)"
          >
            <el-option
              v-for="t in techs"
              :key="t.id"
              :label="`${t.id} · ${t.name}（${t.department} · 展台 ${t.booth_id}）`"
              :value="t.id"
            />
          </el-select>
        </div>

        <div v-if="targetTech(card)" class="ppt-card__ledger-box">
          <span><strong>Excel 主台账保留：</strong>{{ targetTech(card).id }} · {{ targetTech(card).name }}</span>
          <span>部门：{{ targetTech(card).department }}</span>
          <span>领域：{{ targetTech(card).field }}</span>
          <span>展台：{{ targetTech(card).booth_id }}</span>
          <span v-if="targetTech(card).contributor">第一贡献人：{{ targetTech(card).contributor }}</span>
          <span v-if="targetTech(card).onsite_experts">现场专家：{{ targetTech(card).onsite_experts }}</span>
          <span v-if="targetTech(card).media?.length">当前已有 {{ targetTech(card).media.length }} 张图示</span>
        </div>

        <el-alert
          v-if="cardErrors(card).length"
          type="error"
          :closable="false"
          show-icon
          class="ppt-card__alert"
        >
          待修正:{{ cardErrors(card).join('；') }}
        </el-alert>
        <el-alert
          v-if="card.serverWarnings?.length"
          type="warning"
          :closable="false"
          show-icon
          class="ppt-card__alert"
        >
          提示:{{ card.serverWarnings.join('；') }}
        </el-alert>

        <el-form label-width="96px" size="small">
          <div v-if="card.mode === 'create'" class="ppt-card__grid">
            <el-form-item label="技术编号">
              <el-input v-model="card.fields.id" placeholder="如 T021" @update:model-value="onCardEdit(card)" />
            </el-form-item>
            <el-form-item label="技术名称">
              <el-input v-model="card.fields.name" @update:model-value="onCardEdit(card)" />
            </el-form-item>
            <el-form-item label="所属部门">
              <el-input v-model="card.fields.department" @update:model-value="onCardEdit(card)" />
            </el-form-item>
            <el-form-item label="技术领域">
              <el-input v-model="card.fields.field" placeholder="如 人工智能" @update:model-value="onCardEdit(card)" />
            </el-form-item>
            <el-form-item label="展台编号">
              <el-autocomplete
                v-model="card.fields.booth_id"
                :fetch-suggestions="queryBooths"
                placeholder="选择或输入展台编号"
                class="ppt-card__booth"
                clearable
                @update:model-value="onCardEdit(card)"
                @select="(item) => onBoothSelect(card, item)"
              >
                <template #default="{ item }">
                  <span>{{ item.value }} · {{ item.name }}</span>
                </template>
              </el-autocomplete>
            </el-form-item>
            <el-form-item label="第一贡献人">
              <el-input
                v-model="card.fields.contributor"
                placeholder="选填,仅记录成果第一技术贡献人"
                @update:model-value="onCardEdit(card)"
              />
            </el-form-item>
            <el-form-item label="现场专家" required>
              <el-input
                v-model="card.fields.onsite_experts"
                placeholder="必填,多位用顿号（、）分隔"
                @update:model-value="onCardEdit(card)"
              />
            </el-form-item>
            <el-form-item label="所属展区">
              <el-select
                v-model="card.fields.zone"
                placeholder="选择展区（留空自动归类）"
                clearable
                class="ppt-card__booth"
                @change="onZoneChange(card)"
              >
                <el-option v-for="z in MAIN_ZONES" :key="z" :label="z" :value="z" />
              </el-select>
            </el-form-item>
            <el-form-item label="展区分类">
              <el-select
                v-model="card.fields.sub_zone"
                :disabled="card.fields.zone !== AI_STACK_ZONE"
                :placeholder="card.fields.zone === AI_STACK_ZONE ? '请选择 AI全栈分类' : '仅 AI全栈需选分类'"
                clearable
                class="ppt-card__booth"
                @change="onSubZoneChange(card)"
              >
                <el-option v-for="sz in AI_STACK_SUB_ZONES" :key="sz" :label="sz" :value="sz" />
              </el-select>
            </el-form-item>
          </div>

          <el-form-item label="技术简介">
            <el-input v-model="card.fields.summary" type="textarea" :rows="2" @update:model-value="onCardEdit(card)" />
            <div v-if="showPptDraft(card, 'summary')" class="ppt-draft-box">
              <span class="ppt-draft-box__label">PPT 抽取稿：</span>
              <span class="ppt-draft-box__text">{{ card.pptFields.summary }}</span>
              <el-button link type="primary" size="small" @click="adoptPptField(card, 'summary')">
                采纳 PPT 文案
              </el-button>
            </div>
          </el-form-item>

          <el-form-item label="解决的问题">
            <el-input v-model="card.fields.problems" type="textarea" :rows="2" @update:model-value="onCardEdit(card)" />
            <div v-if="showPptDraft(card, 'problems')" class="ppt-draft-box">
              <span class="ppt-draft-box__label">PPT 抽取稿：</span>
              <span class="ppt-draft-box__text">{{ card.pptFields.problems }}</span>
              <el-button link type="primary" size="small" @click="adoptPptField(card, 'problems')">
                采纳 PPT 文案
              </el-button>
            </div>
          </el-form-item>

          <el-form-item label="核心技术">
            <el-input v-model="card.fields.core_tech" type="textarea" :rows="2" @update:model-value="onCardEdit(card)" />
          </el-form-item>
          <el-form-item label="应用场景">
            <el-input v-model="card.fields.scenarios" type="textarea" :rows="2" @update:model-value="onCardEdit(card)" />
          </el-form-item>
          <el-form-item label="技术优势">
            <el-input v-model="card.fields.advantages" type="textarea" :rows="2" @update:model-value="onCardEdit(card)" />
          </el-form-item>
          <el-form-item label="落地案例">
            <el-input v-model="card.fields.cases" type="textarea" :rows="2" @update:model-value="onCardEdit(card)" />
          </el-form-item>
        </el-form>

        <div class="ppt-media-section">
          <div class="ppt-media-section__head">
            <span>
              <strong>提取图示（{{ card.images.length }} 张）</strong>
              <span class="ppt-media-section__tip">勾选保留后将随成果展示在参观端详情页，并供 AI 检索</span>
            </span>
            <el-checkbox
              v-if="card.mode === 'enrich' && targetTech(card)?.media?.length"
              v-model="card.keepExistingMedia"
              size="small"
            >
              保留该成果原有图示，不使用本次 PPT 图片
            </el-checkbox>
          </div>

          <div
            v-if="card.images.length && !(card.mode === 'enrich' && card.keepExistingMedia)"
            class="ppt-media-grid"
          >
            <div
              v-for="img in card.images"
              :key="`${img.staging_id}/${img.filename}`"
              :class="['ppt-media-item', { 'ppt-media-item--excluded': !img.selected }]"
            >
              <div class="ppt-media-item__preview">
                <img :src="img.preview_url" :alt="img.caption || `第${img.slide_no}页图示`" loading="lazy" />
                <span class="ppt-media-item__badge">第 {{ img.slide_no }} 页</span>
              </div>
              <div class="ppt-media-item__controls">
                <el-checkbox v-model="img.selected" size="small">
                  {{ img.selected ? '保留导入' : '已剔除' }}
                </el-checkbox>
                <el-input
                  v-model="img.caption"
                  size="small"
                  placeholder="填写图注（展示给参观者并参与 AI 检索）"
                  :disabled="!img.selected"
                />
              </div>
            </div>
          </div>
          <p v-else-if="!card.images.length" class="ppt-media-section__empty">
            该文档未检测到有效内容图片（已自动过滤小图标与重复母版装饰图）。
          </p>
        </div>
      </div>

      <div class="ppt-import-page__actions">
        <el-button
          type="primary"
          :disabled="!validCards.length || committing"
          :loading="committing"
          @click="onCommit"
        >
          确认导入 {{ validCards.length }} 项
        </el-button>
        <span v-if="validCards.length < cards.length" class="ppt-import-page__hint">
          {{ cards.length - validCards.length }} 张卡片信息不全,不会被导入。
        </span>
      </div>
    </el-card>

    <el-card v-if="commitResult" shadow="never" class="ppt-import-step">
      <el-result icon="success" title="导入成功" sub-title="知识库已更新,前台即可搜索到新成果">
        <template #extra>
          <div class="ppt-import-page__result">
            <p v-if="commitResult.added.techs">新增技术成果 {{ commitResult.added.techs }} 项</p>
            <p v-if="commitResult.updated?.techs">补充/更新技术成果 {{ commitResult.updated.techs }} 项</p>
            <p v-if="commitResult.added.booths?.length">
              自动创建占位展台:{{ commitResult.added.booths.join('、') }}
            </p>
            <p v-if="commitResult.added.experts?.length">
              自动收录现场专家:{{ commitResult.added.experts.join('、') }}
            </p>
            <p v-if="commitResult.removed?.experts?.length">
              已清理旧现场专家:{{ commitResult.removed.experts.join('、') }}
            </p>
            <p v-if="commitResult.added.departments.length">
              新增部门:{{ commitResult.added.departments.join('、') }}
            </p>
            <p v-if="commitResult.skipped">跳过重复 {{ commitResult.skipped }} 条</p>
          </div>
        </template>
      </el-result>
    </el-card>
  </div>
</template>

<style scoped>
.ppt-import-page {
  max-width: 1100px;
  margin: 0 auto;
  padding: 32px 24px 48px;
  color: var(--ink-600);
}

.admin-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  background: var(--card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  padding: 16px 22px;
  margin-bottom: 22px;
  box-shadow: var(--shadow-sm);
}

.admin-header h1 {
  color: var(--ink-900);
  font-size: 20px;
  font-weight: 700;
}

.admin-header__links {
  display: flex;
  gap: 16px;
}

.admin-header__link {
  color: var(--brand-purple);
  text-decoration: none;
  font-size: 13.5px;
  font-weight: 500;
}

.admin-header__link:hover {
  text-decoration: underline;
}

.ppt-import-step {
  margin-bottom: 18px;
  border-radius: 16px;
  border-color: var(--border-subtle);
  box-shadow: var(--shadow-sm);
}

.ppt-import-page__upload-icon {
  color: var(--accent);
  margin-bottom: 10px;
  display: inline-flex;
  padding: 12px;
  border-radius: 14px;
  background: #f3ecff;
}

.ppt-import-page__split-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 12px;
  margin-bottom: 14px;
}

.ppt-import-page__split-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-700, #334155);
}

.ppt-import-page__split-tip {
  font-size: 12.5px;
  color: var(--ink-500, #64748b);
}

.ppt-card {
  border: 1px solid var(--border-subtle);
  background: var(--surface-soft);
  border-radius: 12px;
  padding: 16px 18px;
  margin-bottom: 16px;
}

.ppt-card__head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 10px;
  margin-bottom: 12px;
}

.ppt-card__file {
  font-weight: 700;
  color: var(--ink-900);
}

.ppt-card__head-actions {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.ppt-card__mode-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px 14px;
  margin-bottom: 12px;
}

.ppt-card__target-select {
  flex: 1;
  min-width: 280px;
}

.ppt-card__ledger-box {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 18px;
  padding: 10px 14px;
  margin-bottom: 12px;
  border-radius: 10px;
  background: #eef4ff;
  border: 1px solid #d5e4ff;
  font-size: 12.5px;
  color: var(--ink-700, #334155);
}

.ppt-card__alert {
  margin-bottom: 10px;
}

.ppt-card__grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  column-gap: 16px;
}

.ppt-card__booth {
  width: 100%;
}

.ppt-draft-box {
  margin-top: 6px;
  padding: 8px 10px;
  border-radius: 8px;
  background: #fffbeb;
  border: 1px solid #fde68a;
  font-size: 12.5px;
  line-height: 1.5;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
  width: 100%;
}

.ppt-draft-box__label {
  font-weight: 600;
  color: #92400e;
}

.ppt-draft-box__text {
  flex: 1;
  min-width: 200px;
  color: #78350f;
}

.ppt-media-section {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed var(--border-subtle);
}

.ppt-media-section__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
  font-size: 13px;
}

.ppt-media-section__tip {
  margin-left: 8px;
  font-size: 12px;
  color: var(--ink-500);
}

.ppt-media-section__empty {
  font-size: 12.5px;
  color: var(--ink-500);
}

.ppt-media-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 12px;
}

.ppt-media-item {
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  background: #ffffff;
  overflow: hidden;
  transition: opacity 0.2s;
}

.ppt-media-item--excluded {
  opacity: 0.5;
}

.ppt-media-item__preview {
  position: relative;
  aspect-ratio: 16 / 10;
  background: #f1f5f9;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.ppt-media-item__preview img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.ppt-media-item__badge {
  position: absolute;
  top: 6px;
  left: 6px;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.72);
  color: #ffffff;
  font-size: 11px;
  font-weight: 600;
}

.ppt-media-item__controls {
  padding: 8px 10px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ppt-import-page__actions {
  margin-top: 14px;
  display: flex;
  align-items: center;
  gap: 14px;
}

.ppt-import-page__hint {
  font-size: 13px;
  color: #c0392b;
}

.ppt-import-page__result {
  text-align: left;
  font-size: 14px;
  color: var(--ink-600);
  line-height: 1.9;
}
</style>
