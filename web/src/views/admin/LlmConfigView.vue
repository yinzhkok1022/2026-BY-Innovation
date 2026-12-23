<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { fetchLlmConfig, saveLlmConfig, testLlmConfig } from '../../api/admin'

const form = reactive({
  mock_ai: true,
  llm_base_url: '',
  llm_api_key: '',
  llm_model: '',
  llm_verify_ssl: true,
  llm_proxy_mode: 'auto',
  llm_timeout_seconds: 45,
  vision_base_url: '',
  vision_api_key: '',
  vision_model: '',
})
const keySet = ref(false)
const maskedKey = ref('')
const visionKeySet = ref(false)
const maskedVisionKey = ref('')
const loading = ref(false)
const saving = ref(false)
const testing = ref(false)
const testingVision = ref(false)
const clearing = ref(false)
const clearingVision = ref(false)
const probeResult = ref(null)
const visionProbeResult = ref(null)

function applyConfigResponse(cfg) {
  form.mock_ai = cfg.mock_ai
  form.llm_base_url = cfg.llm_base_url || ''
  form.llm_model = cfg.llm_model || ''
  form.llm_verify_ssl = cfg.llm_verify_ssl !== false
  form.llm_proxy_mode = cfg.llm_proxy_mode || 'auto'
  const timeoutVal = Number(cfg.llm_timeout_seconds)
  form.llm_timeout_seconds = Number.isFinite(timeoutVal) ? timeoutVal : 45
  form.llm_api_key = '' // 密码框不回显,key 留空表示保留已配置值
  keySet.value = Boolean(cfg.llm_api_key_set)
  maskedKey.value = cfg.llm_api_key || ''

  form.vision_base_url = cfg.vision_base_url || ''
  form.vision_model = cfg.vision_model || ''
  form.vision_api_key = ''
  visionKeySet.value = Boolean(cfg.vision_api_key_set)
  maskedVisionKey.value = cfg.vision_api_key || ''
}

async function load() {
  loading.value = true
  try {
    const cfg = await fetchLlmConfig()
    applyConfigResponse(cfg)
  } catch (err) {
    ElMessage.error(err.message || '配置加载失败')
  } finally {
    loading.value = false
  }
}

function normalizedTimeoutSeconds() {
  const timeoutVal = Number(form.llm_timeout_seconds)
  return Number.isFinite(timeoutVal) ? timeoutVal : 45
}

async function onSave() {
  saving.value = true
  try {
    const cfg = await saveLlmConfig({
      ...form,
      llm_timeout_seconds: normalizedTimeoutSeconds(),
    })
    applyConfigResponse(cfg)
    ElMessage.success('配置已保存并立即生效')
  } catch (err) {
    ElMessage.error(err.message || '保存失败')
  } finally {
    saving.value = false
  }
}

async function onTest() {
  testing.value = true
  probeResult.value = null
  try {
    const res = await testLlmConfig({
      target: 'llm',
      llm_base_url: form.llm_base_url,
      llm_api_key: form.llm_api_key,
      llm_model: form.llm_model,
      llm_verify_ssl: form.llm_verify_ssl,
      llm_proxy_mode: form.llm_proxy_mode,
      llm_timeout_seconds: normalizedTimeoutSeconds(),
    })
    probeResult.value = res
    if (res.ok) {
      ElMessage.success(`连接成功(${res.latency_ms}ms)`)
    } else {
      ElMessage.error(res.detail || '连接测试失败')
    }
  } catch (err) {
    probeResult.value = { ok: false, detail: err.message || '测试请求失败' }
    ElMessage.error(err.message || '测试请求失败')
  } finally {
    testing.value = false
  }
}

async function onTestVision() {
  testingVision.value = true
  visionProbeResult.value = null
  try {
    const res = await testLlmConfig({
      target: 'vision',
      llm_base_url: form.llm_base_url,
      llm_api_key: form.llm_api_key,
      llm_verify_ssl: form.llm_verify_ssl,
      llm_proxy_mode: form.llm_proxy_mode,
      llm_timeout_seconds: normalizedTimeoutSeconds(),
      vision_base_url: form.vision_base_url,
      vision_api_key: form.vision_api_key,
      vision_model: form.vision_model,
    })
    visionProbeResult.value = res
    if (res.ok) {
      ElMessage.success(`视觉模型连接成功(${res.latency_ms}ms)`)
    } else {
      ElMessage.error(res.detail || '视觉模型测试失败')
    }
  } catch (err) {
    visionProbeResult.value = { ok: false, detail: err.message || '测试请求失败' }
    ElMessage.error(err.message || '测试请求失败')
  } finally {
    testingVision.value = false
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
    applyConfigResponse(cfg)
    ElMessage.success('已清除 API Key')
  } catch (err) {
    ElMessage.error(err.message || '清除失败')
  } finally {
    clearing.value = false
  }
}

async function onClearVisionKey() {
  try {
    await ElMessageBox.confirm(
      '清除后视觉模型将不再使用独立密钥(如已配置主模型密钥则自动复用)。确定清除?',
      '清除视觉模型密钥',
      { type: 'warning', confirmButtonText: '清除', cancelButtonText: '取消' },
    )
  } catch {
    return /* 用户取消 */
  }
  clearingVision.value = true
  try {
    const cfg = await saveLlmConfig({ clear_vision_api_key: true })
    applyConfigResponse(cfg)
    ElMessage.success('已清除视觉模型独立密钥')
  } catch (err) {
    ElMessage.error(err.message || '清除失败')
  } finally {
    clearingVision.value = false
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

    <el-card shadow="never" class="llm-config-card" v-loading="loading">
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
            placeholder="OpenAI 兼容接口,支持内网固定 IP,如 http://10.x.x.x:8000/v1 或 https://api.example.com/v1"
          />
        </el-form-item>
        <el-form-item label="API Key">
          <el-input
            v-model="form.llm_api_key"
            type="password"
            show-password
            :placeholder="keySet ? `已配置(${maskedKey}),留空表示保留` : '尚未配置（内网无鉴权模型可填占位值如 EMPTY）'"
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
          <el-input v-model="form.llm_model" placeholder="如 gpt-4o-mini / qwen2.5-72b" />
        </el-form-item>
        <el-form-item label="校验 HTTPS 证书">
          <el-switch v-model="form.llm_verify_ssl" />
          <span class="llm-config-page__tip">内网固定 IP 使用自签名 HTTPS 证书时可关闭</span>
        </el-form-item>
        <el-form-item label="连接代理策略">
          <el-radio-group v-model="form.llm_proxy_mode" size="small">
            <el-radio-button value="auto">自动（推荐）</el-radio-button>
            <el-radio-button value="direct">直连（绕过代理）</el-radio-button>
            <el-radio-button value="system">跟随系统代理</el-radio-button>
          </el-radio-group>
          <span class="llm-config-page__tip">自动：固定 IP 与内网域名直连，公网域名走系统代理（失败时自动尝试直连）</span>
        </el-form-item>
        <el-form-item label="单次请求超时">
          <el-input-number
            v-model="form.llm_timeout_seconds"
            :min="10"
            :max="120"
            :step="5"
          />
          <span class="llm-config-page__unit">秒</span>
          <span class="llm-config-page__tip">推理模型（如 MiniMax-M2.7）建议设 45~60 秒；超时不重试，充分利用预算</span>
        </el-form-item>
        <el-form-item>
          <el-button :loading="testing" :disabled="saving || loading" @click="onTest">测试连接</el-button>
        </el-form-item>

        <el-alert
          v-if="probeResult"
          :type="probeResult.ok ? 'success' : 'error'"
          :closable="true"
          show-icon
          class="llm-config-page__probe"
          @close="probeResult = null"
        >
          <template #title>
            <span v-if="probeResult.ok">
              连接成功（耗时 {{ probeResult.latency_ms }} ms）
            </span>
            <span v-else>
              连接失败{{ probeResult.latency_ms != null ? `（耗时 ${probeResult.latency_ms} ms）` : '' }}
            </span>
          </template>
          <p v-if="probeResult.ok" class="llm-config-page__probe-text">
            模型返回：{{ probeResult.reply || '（空响应）' }}
          </p>
          <p v-else class="llm-config-page__probe-text">
            {{ probeResult.detail }}
          </p>
        </el-alert>

        <el-divider content-position="left">PPT / PDF 导入视觉模型（可选）</el-divider>
        <p class="llm-config-page__section-desc">
          用于 PPT / PDF 导入时识别架构图、流程图、表格截图、扫描页等图示并抽取技术字段；留空视觉模型名称时仅解析文档文本。接口地址与 API Key 留空则自动复用上方主模型配置。
        </p>

        <el-form-item label="视觉模型名称">
          <el-input
            v-model="form.vision_model"
            placeholder="留空则不启用识图,如 qwen-vl-max / gpt-4o-mini / glm-4v-flash"
          />
        </el-form-item>
        <el-form-item label="视觉接口地址">
          <el-input
            v-model="form.vision_base_url"
            placeholder="可选,留空默认复用主模型地址,支持内网固定 IP(如 http://10.x.x.x:8001/v1)"
          />
        </el-form-item>
        <el-form-item label="视觉 API Key">
          <el-input
            v-model="form.vision_api_key"
            type="password"
            show-password
            :placeholder="visionKeySet ? `已单独配置(${maskedVisionKey}),留空表示保留` : '可选,留空默认复用上方主模型 API Key'"
          />
          <el-button
            v-if="visionKeySet"
            link
            type="danger"
            :loading="clearingVision"
            class="llm-config-page__clear"
            @click="onClearVisionKey"
          >
            清除视觉密钥
          </el-button>
        </el-form-item>
        <el-form-item>
          <el-button
            :loading="testingVision"
            :disabled="saving || loading"
            @click="onTestVision"
          >
            测试视觉模型
          </el-button>
        </el-form-item>

        <el-alert
          v-if="visionProbeResult"
          :type="visionProbeResult.ok ? 'success' : 'error'"
          :closable="true"
          show-icon
          class="llm-config-page__probe"
          @close="visionProbeResult = null"
        >
          <template #title>
            <span v-if="visionProbeResult.ok">
              视觉模型连通成功（耗时 {{ visionProbeResult.latency_ms }} ms）
            </span>
            <span v-else>
              视觉模型测试失败{{ visionProbeResult.latency_ms != null ? `（耗时 ${visionProbeResult.latency_ms} ms）` : '' }}
            </span>
          </template>
          <p v-if="visionProbeResult.ok" class="llm-config-page__probe-text">
            模型返回：{{ visionProbeResult.reply || '（空响应）' }}
          </p>
          <p v-else class="llm-config-page__probe-text">
            {{ visionProbeResult.detail }}
          </p>
        </el-alert>

        <div class="llm-config-page__footer">
          <el-button
            type="primary"
            :loading="saving"
            :disabled="testing || testingVision"
            @click="onSave"
          >
            保存配置
          </el-button>
        </div>
      </el-form>
    </el-card>
  </div>
</template>

<style scoped>
.llm-config-page {
  max-width: 780px;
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

.admin-header__link {
  color: var(--brand-purple);
  text-decoration: none;
  font-size: 13.5px;
  font-weight: 500;
}

.admin-header__link:hover {
  text-decoration: underline;
}

.llm-config-card {
  border-radius: 16px;
  border-color: var(--border-subtle);
  box-shadow: var(--shadow-sm);
}

.llm-config-page__unit {
  margin-left: 8px;
  font-size: 13px;
  color: var(--ink-600);
}

.llm-config-page__tip {
  margin-left: 10px;
  font-size: 12px;
  color: var(--ink-500);
}

.llm-config-page__section-desc {
  margin: 0 0 16px 130px;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--ink-500);
}

.llm-config-page__clear {
  margin-left: 10px;
}

.llm-config-page__probe {
  margin: 0 0 14px 130px;
  width: auto;
}

.llm-config-page__probe-text {
  margin: 4px 0 0;
  font-size: 13px;
  word-break: break-word;
}

.llm-config-page__footer {
  margin-top: 20px;
  padding-left: 130px;
}
</style>
