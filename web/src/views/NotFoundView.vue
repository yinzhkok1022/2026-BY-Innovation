<script setup>
import { useRouter } from 'vue-router'

const router = useRouter()
</script>

<template>
  <div class="kiosk-subpage not-found">
    <div class="not-found__card kiosk-glass">
      <h1>404</h1>
      <p>页面不存在或已被移除。</p>
      <button class="not-found__btn" @click="router.push('/')">返回撮合首页</button>
    </div>
  </div>
</template>

<style scoped>
.not-found {
  align-items: center;
  justify-content: center;
}

.not-found__card {
  max-width: 460px;
  width: 100%;
  padding: 56px 36px;
  text-align: center;
}

.not-found__card h1 {
  font-size: 64px;
  font-weight: 900;
  background: var(--kiosk-grad-cta);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  margin-bottom: 12px;
}

.not-found__card p {
  font-size: 16px;
  color: var(--kiosk-text-2);
}

.not-found__btn {
  margin-top: 26px;
  min-height: 52px;
  padding: 0 32px;
  border: none;
  border-radius: 999px;
  background: var(--kiosk-grad-cta);
  color: #ffffff;
  font-size: 16px;
  font-weight: 700;
  cursor: pointer;
  box-shadow: 0 8px 24px rgba(37, 99, 235, 0.44);
}
</style>
