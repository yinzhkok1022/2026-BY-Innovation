<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { commitImport, downloadTemplate, validateImport } from '../../api/admin'
import AppIcon from '../../components/AppIcon.vue'
import { formatZoneLabel } from '../../utils/zonePalette'

const rows = ref([])
const summary = ref(null)
const commitResult = ref(null)
const uploading = ref(false)
const committing = ref(false)

const validRows = computed(() => rows.value.filter((row) => row.status !== 'error'))
const errorCount = computed(() => rows.value.filter((row) => row.status === 'error').length)
const newDepartments = computed(() => {
  const names = validRows.value
    .filter((row) => row.status === 'warning' && row.errors?.some((e) => e.includes('不在部门字典中')))
    .map((row) => row.data?.department)
    .filter(Boolean)
  return [...new Set(names)]
})
const newBooths = computed(() => {
  const ids = validRows.value
    .filter((row) => row.status === 'warning' && row.errors?.some((e) => e.includes('不在当前展台库中')))
    .map((row) => row.data?.booth_id)
    .filter(Boolean)
  return [...new Set(ids)]
})
const updatedTechIds = computed(() => {
  const ids = validRows.value
    .filter((row) => row.action === 'update' || row.errors?.some((e) => e.includes('将更新台账字段')))
    .map((row) => row.data?.id)
    .filter(Boolean)
  return [...new Set(ids)]
})

async function onDownloadTemplate() {
  const blob = await downloadTemplate()
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = '技术成果导入模板.xlsx'
  link.click()
  URL.revokeObjectURL(url)
}

async function doUpload({ file }) {
  uploading.value = true
  rows.value = []
  summary.value = null
  commitResult.value = null
  try {
    const result = await validateImport(file)
    rows.value = result.rows
    summary.value = result.summary
  } catch (err) {
    ElMessage.error(err.message || '上传失败')
  } finally {
    uploading.value = false
  }
}

async function onCommit() {
  if (!validRows.value.length) return
  committing.value = true
  try {
    const discarded = errorCount.value
    const result = await commitImport(validRows.value)
    commitResult.value = { ...result, discarded }
    ElMessage.success(
      discarded > 0
        ? `知识库已更新（已自动丢弃 ${discarded} 条错误行）`
        : '知识库已更新,前台即可搜索到新成果',
    )
  } catch (err) {
    ElMessage.error(err.message || '导入失败')
  } finally {
    committing.value = false
  }
}

function rowClass({ row }) {
  if (row.status === 'error') return 'import-row--error'
  if (row.status === 'warning') return 'import-row--warning'
  return ''
}
</script>

<template>
  <div class="import-page">
    <header class="admin-header">
      <h1>成果导入 · Excel 单表导入</h1>
      <div class="admin-header__links">
        <router-link to="/admin/import/ppt" class="admin-header__link">PPT / PDF 导入</router-link>
        <router-link to="/admin" class="admin-header__link">← 管理后台</router-link>
      </div>
    </header>

    <el-card shadow="never" class="import-step">
      <template #header>① 下载标准模板(单表:技术成果)</template>
      <div class="import-page__template-row">
        <el-button type="primary" @click="onDownloadTemplate">下载模板</el-button>
        <p class="import-page__template-tip">
          必填列:部门、标题、技术领域、技术简介、现场专家(多位可用顿号分隔)、展台编号(技术编号由系统自动分配,同名标题将更新已有成果);建议填写「展区」(AI全栈/安全/生态/综合)与「展区分类」(仅AI全栈:辅助研发/基础设施/应用);「技术展联系人」列导入时自动忽略不保存。
        </p>
      </div>
    </el-card>

    <el-card shadow="never" class="import-step">
      <template #header>② 上传填好的 Excel,系统自动识别表头并校验</template>
      <el-upload
        drag
        accept=".xlsx"
        :show-file-list="false"
        :http-request="doUpload"
      >
        <div class="import-page__upload-icon">
          <AppIcon name="upload" :size="36" />
        </div>
        <div class="el-upload__text">拖拽文件到此处,或<em>点击选择 .xlsx 文件</em></div>
      </el-upload>
    </el-card>

    <el-card v-if="summary" shadow="never" class="import-step">
      <template #header>
        ③ 校验结果:共 {{ rows.length }} 行,
        <el-tag type="success" size="small">可导入 {{ summary.ok }}</el-tag>
        <el-tag type="warning" size="small">警告 {{ summary.warning }}</el-tag>
        <el-tag type="danger" size="small">错误 {{ summary.error }}</el-tag>
      </template>

      <el-alert
        v-if="newDepartments.length"
        type="warning"
        :closable="false"
        show-icon
        class="import-page__dept-alert"
      >
        以下部门不在现有字典中,导入后将自动新增:
        <el-tag v-for="name in newDepartments" :key="name" size="small" class="import-page__dept-tag">
          {{ name }}
        </el-tag>
      </el-alert>

      <el-alert
        v-if="updatedTechIds.length"
        type="info"
        :closable="false"
        show-icon
        class="import-page__dept-alert"
      >
        以下编号已存在于成果库，导入后将更新台账字段并无损保留已关联的 PPT 资料与图示:
        <el-tag v-for="id in updatedTechIds" :key="id" size="small" class="import-page__dept-tag">
          {{ id }}
        </el-tag>
      </el-alert>

      <el-alert
        v-if="newBooths.length"
        type="warning"
        :closable="false"
        show-icon
        class="import-page__dept-alert"
      >
        以下展台编号不在现有展台库中,导入后将自动创建占位展台:
        <el-tag v-for="id in newBooths" :key="id" size="small" class="import-page__dept-tag">
          {{ id }}
        </el-tag>
      </el-alert>

      <el-table :data="rows" :row-class-name="rowClass" size="small" border>
        <el-table-column prop="row_id" label="行号" width="64" />
        <el-table-column label="状态" width="84">
          <template #default="{ row }">
            <el-tag v-if="row.status === 'ok'" type="success" size="small">通过</el-tag>
            <el-tag v-else-if="row.status === 'warning'" type="warning" size="small">警告</el-tag>
            <el-tag v-else type="danger" size="small">错误</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="编号 / 标题" min-width="200">
          <template #default="{ row }">
            {{ row.data?.id ? row.data.id + ' · ' : '' }}{{ row.data?.name || '—' }}
          </template>
        </el-table-column>
        <el-table-column label="部门" width="120">
          <template #default="{ row }">{{ row.data?.department || '—' }}</template>
        </el-table-column>
        <el-table-column label="第一贡献人" width="104">
          <template #default="{ row }">{{ row.data?.contributor || '—' }}</template>
        </el-table-column>
        <el-table-column label="现场专家" width="120">
          <template #default="{ row }">{{ row.data?.onsite_experts || '—' }}</template>
        </el-table-column>
        <el-table-column label="展台" width="80">
          <template #default="{ row }">{{ row.data?.booth_id || '—' }}</template>
        </el-table-column>
        <el-table-column label="展区" width="128">
          <template #default="{ row }">
            <span v-if="row.data?.zone">
              {{ formatZoneLabel(row.data.zone, row.data.sub_zone) }}
            </span>
            <span v-else>自动归类</span>
          </template>
        </el-table-column>
        <el-table-column prop="errors" label="问题说明" min-width="240">
          <template #default="{ row }">
            <span v-if="row.errors.length" class="import-page__errors">{{ row.errors.join(';') }}</span>
            <span v-else>—</span>
          </template>
        </el-table-column>
      </el-table>

      <div class="import-page__actions">
        <el-button
          type="primary"
          :disabled="!validRows.length || committing"
          :loading="committing"
          @click="onCommit"
        >
          {{ errorCount > 0 && validRows.length > 0 ? `确认导入 ${validRows.length} 条有效行` : '确认导入' }}
        </el-button>
        <span v-if="errorCount > 0 && validRows.length > 0" class="import-page__hint import-page__hint--warn">
          存在 {{ errorCount }} 条错误行，提交时将自动丢弃，仅导入其余 {{ validRows.length }} 条有效记录。
        </span>
        <span v-else-if="errorCount > 0 && !validRows.length" class="import-page__hint">
          全部 {{ errorCount }} 行均存在错误，无可导入的有效数据，请修正后重新上传。
        </span>
      </div>
    </el-card>

    <el-card v-if="commitResult" shadow="never" class="import-step">
      <el-result icon="success" title="导入成功" sub-title="知识库已更新,前台即可搜索到新成果">
        <template #extra>
          <div class="import-page__result">
            <p>新增技术成果 {{ commitResult.added.techs }} 项</p>
            <p v-if="commitResult.updated?.techs">
              更新已有技术成果 {{ commitResult.updated.techs }} 项（已保留关联 PPT 资料与图示）
            </p>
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
            <p v-if="commitResult.discarded">已自动丢弃错误行 {{ commitResult.discarded }} 条</p>
            <p v-if="commitResult.skipped">跳过重复行 {{ commitResult.skipped }} 条</p>
          </div>
        </template>
      </el-result>
    </el-card>
  </div>
</template>

<style scoped>
.import-page__upload-icon {
  color: var(--primary);
  margin-bottom: 10px;
  display: inline-flex;
  padding: 12px;
  border-radius: 14px;
  background: #eff2ff;
}

.import-page {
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

.import-step {
  margin-bottom: 18px;
  border-radius: 16px;
  border-color: var(--border-subtle);
  box-shadow: var(--shadow-sm);
}

.import-page__template-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px 16px;
}

.import-page__template-tip {
  font-size: 13px;
  color: var(--ink-500);
  line-height: 1.6;
}

.import-page__dept-alert {
  margin-bottom: 12px;
}

.import-page__dept-tag {
  margin-left: 8px;
}

.import-page__errors {
  color: #c0392b;
  font-size: 13px;
}

.import-page__actions {
  margin-top: 14px;
  display: flex;
  align-items: center;
  gap: 14px;
}

.import-page__hint {
  font-size: 13px;
  color: #c0392b;
}

.import-page__hint--warn {
  color: #b45309;
}

.import-page__result {
  text-align: left;
  font-size: 14px;
  color: var(--ink-600);
  line-height: 1.9;
}

:deep(.import-row--error) {
  background: #fdecea;
}

:deep(.import-row--warning) {
  background: #fff7e0;
}
</style>
