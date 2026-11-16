<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { fetchLlmConfig, saveLlmConfig } from '../../api/admin'

const form = reactive({
  mock_ai: true,
  llm_base_url: '',
  llm_api_key: '',
  llm_model: '',
})
const keySet = ref(false)
const maskedKey = ref('')
const loading = ref(false)
const saving = ref(false)
const clearing = ref(false)

async function load() {
  loading.value = true
  try {
    const cfg = await fetchLlmConfig()
    form.mock_ai = cfg.mock_ai
    form.llm_base_url = cfg.llm_base_url
    form.llm_model = cfg.llm_model
    form.llm_api_key = '' // 密码框不回显,key 留空表示保留已配置值
    keySet.value = cfg.llm_api_key_set
    maskedKey.value = cfg.llm_api_key
  } catch (err) {
    ElMessage.error(err.message || '配置加载失败')
  } finally {
    loading.value = false
  }
}

async function onSave() {
  saving.value = true
  try {
    const cfg = await saveLlmConfig({ ...form })
    keySet.value = cfg.llm_api_key_set
    maskedKey.value = cfg.llm_api_key
    form.llm_api_key = ''
    ElMessage.success('配置已保存并立即生效')
  } catch (err) {
    ElMessage.error(err.message || '保存失败')
  } finally {
    saving.value = false
  }
}

async function onClearKey() {
  try {
    await ElMessageBox.confirm(
      '清除后已保存的 API Key 将被吊销,真实调用模式需重新配置密钥。确定清除?',
      '清除密钥',
      { type: 'warning', confirmButtonText: '清除', cancelButtonText: '取消' },
    )
  } catch {
    return /* 用户取消 */
  }
  clearing.value = true
  try {
    const cfg = await saveLlmConfig({ mock_ai: form.mock_ai, clear_api_key: true })
    keySet.value = cfg.llm_api_key_set
    maskedKey.value = cfg.llm_api_key
    form.llm_api_key = ''
    ElMessage.success('已清除 API Key')
  } catch (err) {
    ElMessage.error(err.message || '清除失败')
  } finally {
    clearing.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="llm-config-page">
    <header class="admin-header">
      <h1>大模型配置</h1>
      <router-link to="/admin" class="admin-header__link">← 管理后台</router-link>
    </header>

    <el-card shadow="never" v-loading="loading">
      <template #header>
        运行模式:
        <el-tag :type="form.mock_ai ? 'success' : 'warning'" size="small">
          {{ form.mock_ai ? '离线演示(Mock)' : '真实调用' }}
        </el-tag>
        <span class="llm-config-page__tip">保存后立即生效,无需重启后端</span>
      </template>

      <el-form label-width="130px">
        <el-form-item label="MOCK 模式">
          <el-switch v-model="form.mock_ai" />
          <span class="llm-config-page__tip">开启后完全离线演示,不调用真实大模型</span>
        </el-form-item>
        <el-form-item label="接口地址">
          <el-input
            v-model="form.llm_base_url"
            placeholder="OpenAI 兼容接口,如 https://api.example.com/v1"
          />
        </el-form-item>
        <el-form-item label="API Key">
          <el-input
            v-model="form.llm_api_key"
            type="password"
            show-password
            :placeholder="keySet ? `已配置(${maskedKey}),留空表示保留` : '尚未配置'"
          />
          <el-button
            v-if="keySet"
            link
            type="danger"
            :loading="clearing"
            class="llm-config-page__clear"
            @click="onClearKey"
          >
            清除已保存密钥
          </el-button>
        </el-form-item>
        <el-form-item label="模型名称">
          <el-input v-model="form.llm_model" placeholder="如 gpt-4o-mini" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="saving" @click="onSave">保存配置</el-button>
        </el-form-item>
      </el-form>
    </el-card>
  </div>
</template>

<style scoped>
.llm-config-page {
  max-width: 720px;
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

.admin-header__link {
  color: #6d5bd0;
  text-decoration: none;
  font-size: 14px;
}

.llm-config-page__tip {
  margin-left: 10px;
  font-size: 12px;
  color: #7a85a8;
}

.llm-config-page__clear {
  margin-left: 10px;
}
</style>
