<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuth } from '../../stores/auth'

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
    <el-card class="login-card" shadow="always">
      <h1 class="login-card__title">创新技术展 · 管理后台</h1>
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
    </el-card>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f3f5fb;
}

.login-card {
  width: 360px;
}

.login-card__title {
  color: #1f2a55;
  font-size: 20px;
  text-align: center;
  margin: 0 0 20px;
}

.login-card__submit {
  width: 100%;
}
</style>
