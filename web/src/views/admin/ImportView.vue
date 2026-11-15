<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { commitImport, downloadTemplate, validateImport } from '../../api/admin'

const SHEET_LABEL = { tech: '技术成果', booth: '展台', expert: '专家' }

const rows = ref([])
const summary = ref(null)
const commitResult = ref(null)
const uploading = ref(false)
const committing = ref(false)

const hasError = computed(() => rows.value.some((row) => row.status === 'error'))
const newDepartments = computed(() => {
  const names = rows.value
    .filter((row) => row.status === 'warning')
    .map((row) => row.data?.department)
    .filter(Boolean)
  return [...new Set(names)]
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
  committing.value = true
  try {
    const okRows = rows.value.filter((row) => row.status !== 'error')
    commitResult.value = await commitImport(okRows)
    ElMessage.success('知识库已更新,前台即可搜索到新成果')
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
      <h1>成果导入 · Excel 全表导入</h1>
      <div class="admin-header__links">
        <router-link to="/admin/import/ppt" class="admin-header__link">PPT 导入</router-link>
        <router-link to="/admin" class="admin-header__link">← 管理后台</router-link>
      </div>
    </header>

    <el-card shadow="never" class="import-step">
      <template #header>① 下载标准模板(单工作簿:技术成果 / 展台 / 专家)</template>
      <el-button type="primary" @click="onDownloadTemplate">下载模板</el-button>
    </el-card>

    <el-card shadow="never" class="import-step">
      <template #header>② 上传填好的 Excel,系统自动识别表头并校验</template>
      <el-upload
        drag
        accept=".xlsx"
        :show-file-list="false"
        :http-request="doUpload"
      >
        <div class="import-page__upload-icon">📤</div>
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

      <el-table :data="rows" :row-class-name="rowClass" size="small" border>
        <el-table-column prop="row_id" label="行号" width="64" />
        <el-table-column label="类型" width="90">
          <template #default="{ row }">{{ SHEET_LABEL[row.sheet] }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag v-if="row.status === 'ok'" type="success" size="small">通过</el-tag>
            <el-tag v-else-if="row.status === 'warning'" type="warning" size="small">警告</el-tag>
            <el-tag v-else type="danger" size="small">错误</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="编号 / 名称" min-width="180">
          <template #default="{ row }">
            {{ row.data?.id }} {{ row.data?.name ? '· ' + row.data.name : '' }}
          </template>
        </el-table-column>
        <el-table-column prop="errors" label="问题说明" min-width="260">
          <template #default="{ row }">
            <span v-if="row.errors.length" class="import-page__errors">{{ row.errors.join(';') }}</span>
            <span v-else>—</span>
          </template>
        </el-table-column>
      </el-table>

      <div class="import-page__actions">
        <el-button type="primary" :disabled="hasError || committing" :loading="committing" @click="onCommit">
          确认导入
        </el-button>
        <span v-if="hasError" class="import-page__hint">存在错误行,请修正后重新上传;错误行不会被导入。</span>
      </div>
    </el-card>

    <el-card v-if="commitResult" shadow="never" class="import-step">
      <el-result icon="success" title="导入成功" sub-title="知识库已更新,前台即可搜索到新成果">
        <template #extra>
          <div class="import-page__result">
            <p>新增技术成果 {{ commitResult.added.techs }} 项</p>
            <p>新增展台 {{ commitResult.added.booths }} 个</p>
            <p>新增专家 {{ commitResult.added.experts }} 位</p>
            <p v-if="commitResult.added.departments.length">
              新增部门:{{ commitResult.added.departments.join('、') }}
            </p>
            <p v-if="commitResult.skipped">跳过重复行 {{ commitResult.skipped }} 条</p>
          </div>
        </template>
      </el-result>
    </el-card>
  </div>
</template>

<style scoped>
.import-page__upload-icon {
  font-size: 40px;
  margin-bottom: 8px;
}

.import-page {
  max-width: 1080px;
  margin: 0 auto;
  padding: 40px 24px;
  color: #4a5580;
}

.admin-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 24px;
}

.admin-header h1 {
  color: #1f2a55;
  font-size: 24px;
}

.admin-header__links {
  display: flex;
  gap: 16px;
}

.admin-header__link {
  color: #6d5bd0;
  text-decoration: none;
  font-size: 14px;
}

.import-step {
  margin-bottom: 18px;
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

.import-page__result {
  text-align: left;
  font-size: 14px;
  color: #4a5580;
  line-height: 1.9;
}

:deep(.import-row--error) {
  background: #fdecea;
}

:deep(.import-row--warning) {
  background: #fff7e0;
}
</style>
