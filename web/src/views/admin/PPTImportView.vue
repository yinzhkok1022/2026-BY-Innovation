<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { commitImport, revalidatePptCard, validatePpt } from '../../api/admin'
import { fetchBooths } from '../../api'
import AppIcon from '../../components/AppIcon.vue'

// 与 importer.py REQUIRED['tech'] 一致的必填字段(中文提示名)
const REQUIRED_FIELDS = [
  ['id', '技术编号'],
  ['name', '技术名称'],
  ['department', '所属部门'],
  ['field', '技术领域'],
  ['summary', '技术简介'],
  ['booth_id', '展台编号'],
]

const cards = ref([])
const booths = ref([])
const uploading = ref(false)
const committing = ref(false)
const commitResult = ref(null)

const validCards = computed(() => cards.value.filter(cardValid))

function applyServerValidation(card, row) {
  // blocking_errors / warnings 分离后,新增部门或新展台占位仅作提示,不再阻塞导入
  card.serverErrors = Array.isArray(row?.blocking_errors)
    ? row.blocking_errors
    : (row?.status === 'error' ? (row.errors || []) : [])
  card.serverWarnings = Array.isArray(row?.warnings)
    ? row.warnings
    : (row?.status === 'warning' ? (row.errors || []) : [])
}

function cardErrors(card) {
  const missing = REQUIRED_FIELDS.filter(([key]) => !String(card.fields[key] || '').trim())
    .map(([, label]) => label)
  const localErrors = []
  if (missing.length) {
    localErrors.push(`必填字段缺失: ${missing.join('、')}`)
  }
  const id = String(card.fields.id || '').trim()
  if (id && cards.value.filter((c) => String(c.fields.id || '').trim() === id).length > 1) {
    localErrors.push(`编号「${id}」与本批次其他卡片重复`)
  }
  // 服务端返回的“必填字段缺失”已在上面按当前表单实时计算,避免未完成防抖时残留旧提示
  const serverBlocking = (card.serverErrors || []).filter(
    (msg) => !msg.startsWith('必填字段缺失'),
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

function onCardEdit(card) {
  // 字段修改后立即清除旧的服务端阻塞错误(如旧的重复编号提示),并防抖向服务端重新校验
  card.serverErrors = []
  cancelCardRevalidate(card)
  const seq = card._seq
  card._timer = setTimeout(async () => {
    try {
      const { row } = await revalidatePptCard(card.fields)
      if (card._seq !== seq) return
      applyServerValidation(card, row)
    } catch {
      // 后台防抖校验失败不打断输入,点击确认导入时会再次强校验并给出提示
    }
  }, 250)
}

async function doUpload({ file }) {
  uploading.value = true
  try {
    const result = await validatePpt(file)
    const card = {
      fileName: file.name,
      fields: result.fields,
      serverErrors: [],
      serverWarnings: [],
      meta: result.meta || null,
      _timer: null,
      _seq: 0,
    }
    applyServerValidation(card, result.row)
    cards.value.push(card)
  } catch (err) {
    ElMessage.error(`${file.name}: ${err.message || '解析失败'}`)
  } finally {
    uploading.value = false
  }
}

function visionBadge(meta) {
  if (!meta) return null
  if (meta.mode === 'vision_llm') {
    return { type: 'success', text: `视觉识图 · 已解析 ${meta.image_count} 张图` }
  }
  if (meta.image_count > 0 && meta.mode === 'mock_rule') {
    return { type: 'info', text: `离线规则 · 含 ${meta.image_count} 张图未识图` }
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
    .map((b) => ({ value: b.id, name: b.name }))
  cb(items)
}

function removeCard(index) {
  const [removed] = cards.value.splice(index, 1)
  if (removed) cancelCardRevalidate(removed)
}

async function onCommit() {
  committing.value = true
  try {
    for (const card of cards.value) {
      cancelCardRevalidate(card)
    }
    // 提交前逐卡走服务端重校验:编辑可能仍指向不存在的展台或重复编号,不得写穿
    const results = await Promise.all(
      validCards.value.map(async (card) => {
        const { row } = await revalidatePptCard(card.fields)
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
      errors: [],
      data: { ...card.fields },
    }))
    commitResult.value = await commitImport(rows)
    booths.value = await fetchBooths()
    ElMessage.success('知识库已更新,前台即可搜索到新成果')
  } catch (err) {
    ElMessage.error(err.message || '导入失败')
  } finally {
    committing.value = false
  }
}

onMounted(async () => {
  booths.value = await fetchBooths()
})

onBeforeUnmount(() => {
  for (const card of cards.value) {
    cancelCardRevalidate(card)
  }
})
</script>

<template>
  <div class="ppt-import-page">
    <header class="admin-header">
      <h1>PPT 导入</h1>
      <div class="admin-header__links">
        <router-link to="/admin/llm" class="admin-header__link">大模型/视觉配置</router-link>
        <router-link to="/admin/import" class="admin-header__link">Excel 导入</router-link>
        <router-link to="/admin" class="admin-header__link">← 管理后台</router-link>
      </div>
    </header>

    <el-card shadow="never" class="ppt-import-step">
      <template #header>① 上传 PPT(每个 .pptx 文件对应一项技术成果,可多选)</template>
      <el-upload
        drag
        multiple
        accept=".pptx"
        :show-file-list="false"
        :http-request="doUpload"
      >
        <div class="ppt-import-page__upload-icon">
          <AppIcon name="file" :size="36" />
        </div>
        <div class="el-upload__text">
          拖拽文件到此处,或<em>点击选择 .pptx 文件</em>({{ uploading ? '解析中…' : '抽取为预填值' }})
        </div>
      </el-upload>
    </el-card>

    <el-card v-if="cards.length" shadow="never" class="ppt-import-step">
      <template #header>
        ② 逐卡确认字段(抽取结果为预填值,请人工修正;技术编号与展台编号必须补填)
      </template>

      <div v-for="(card, index) in cards" :key="card.fileName + index" class="ppt-card">
        <div class="ppt-card__head">
          <span class="ppt-card__file">{{ card.fileName }}</span>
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
          <el-button link type="danger" size="small" @click="removeCard(index)">移除</el-button>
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
        <el-form label-width="88px" size="small">
          <div class="ppt-card__grid">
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
                @select="onCardEdit(card)"
              >
                <template #default="{ item }">
                  <span>{{ item.value }} · {{ item.name }}</span>
                </template>
              </el-autocomplete>
            </el-form-item>
          </div>
          <el-form-item label="技术简介">
            <el-input v-model="card.fields.summary" type="textarea" :rows="2" @update:model-value="onCardEdit(card)" />
          </el-form-item>
          <el-form-item label="核心技术">
            <el-input v-model="card.fields.core_tech" type="textarea" :rows="2" @update:model-value="onCardEdit(card)" />
          </el-form-item>
          <el-form-item label="解决的问题">
            <el-input v-model="card.fields.problems" type="textarea" :rows="2" @update:model-value="onCardEdit(card)" />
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
            <p>新增技术成果 {{ commitResult.added.techs }} 项</p>
            <p v-if="commitResult.added.booths?.length">
              自动创建占位展台:{{ commitResult.added.booths.join('、') }}
            </p>
            <p v-if="commitResult.added.experts?.length">
              自动收录驻场专家:{{ commitResult.added.experts.join('、') }}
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

.ppt-card {
  border: 1px solid var(--border-subtle);
  background: var(--surface-soft);
  border-radius: 12px;
  padding: 16px 18px;
  margin-bottom: 14px;
}

.ppt-card__head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}

.ppt-card__file {
  font-weight: 700;
  color: var(--ink-900);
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
