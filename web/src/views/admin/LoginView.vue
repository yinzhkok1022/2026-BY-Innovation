<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuth } from '../../stores/auth'
import AppIcon from '../../components/AppIcon.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuth()

const username = ref('')
const password = ref('')
const loading = ref(false)

// 回跳地址只接受站内相对路径,防 //evil.com / \evil.com 形态的开放重定向
function safeRedirect(target) {
  const path = String(target || '')
  return path.startsWith('/') && !path.startsWith('//') && !path.startsWith('/\\') ? path : '/admin'
}

async function onSubmit() {
  if (!username.value || !password.value) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  loading.value = true
  try {
    await auth.login(username.value, password.value)
    router.push(safeRedirect(route.query.redirect))
  } catch (err) {
    ElMessage.error(err.message || '登录失败')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-card">
      <div class="login-card__brand">
        <span class="login-card__icon"><AppIcon name="spark" :size="22" /></span>
        <h1 class="login-card__title">2026年北研创新技术展 · 管理后台</h1>
        <p class="login-card__sub">请使用管理员账号登录成果与模型配置中心</p>
      </div>
      <el-form @submit.prevent="onSubmit">
        <el-form-item>
          <el-input
            v-model="username"
            placeholder="用户名"
            size="large"
            data-testid="login-username"
          />
        </el-form-item>
        <el-form-item>
          <el-input
            v-model="password"
            type="password"
            placeholder="密码"
            size="large"
            show-password
            data-testid="login-password"
            @keyup.enter="onSubmit"
          />
        </el-form-item>
        <el-button
          type="primary"
          size="large"
          class="login-card__submit"
          :loading="loading"
          data-testid="login-submit"
          @click="onSubmit"
        >
          登 录
        </el-button>
      </el-form>
      <div class="login-card__foot">
        <router-link to="/">← 返回参观前台</router-link>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background:
    radial-gradient(circle at 22% 18%, rgba(76, 111, 255, 0.18) 0%, transparent 45%),
    radial-gradient(circle at 78% 82%, rgba(123, 92, 255, 0.16) 0%, transparent 45%),
    linear-gradient(180deg, #f2f5ff 0%, #e7edff 100%);
}

.login-card {
  width: 396px;
  max-width: 100%;
  background: var(--card);
  border: 1px solid var(--border-subtle);
  border-radius: 22px;
  padding: 34px 32px 26px;
  box-shadow: var(--shadow-lg);
}

.login-card__brand {
  text-align: center;
  margin-bottom: 24px;
}

.login-card__icon {
  width: 48px;
  height: 48px;
  margin: 0 auto 14px;
  border-radius: 14px;
  background: var(--grad-primary);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 8px 20px rgba(76, 111, 255, 0.34);
}

.login-card__title {
  color: var(--ink-900);
  font-size: 20px;
  font-weight: 800;
  margin: 0 0 6px;
}

.login-card__sub {
  font-size: 13px;
  color: var(--ink-500);
}

.login-card__submit {
  width: 100%;
  border: none;
  border-radius: 10px;
  background: var(--grad-primary);
  font-weight: 600;
}

.login-card__foot {
  margin-top: 18px;
  text-align: center;
}

.login-card__foot a {
  font-size: 13px;
  color: var(--brand-purple);
  text-decoration: none;
}

.login-card__foot a:hover {
  text-decoration: underline;
}
</style>
