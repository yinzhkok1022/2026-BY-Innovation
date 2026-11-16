<script setup>
import { useRouter } from 'vue-router'

const router = useRouter()
</script>

<template>
  <div class="not-found">
    <h1>404</h1>
    <p>页面不存在或已被移除。</p>
    <button class="not-found__btn" @click="router.push('/')">返回首页</button>
  </div>
</template>

<style scoped>
.not-found {
  padding: 80px 24px;
  text-align: center;
  color: #b9c2ea;
}

.not-found h1 {
  font-size: 56px;
  color: #ffffff;
  margin-bottom: 12px;
}

.not-found__btn {
  margin-top: 20px;
  padding: 8px 24px;
  border: 1px solid #6d5bd0;
  border-radius: 999px;
  background: transparent;
  color: #9d8fee;
  cursor: pointer;
}

.not-found__btn:hover {
  background: rgba(109, 91, 208, 0.2);
}
</style>
