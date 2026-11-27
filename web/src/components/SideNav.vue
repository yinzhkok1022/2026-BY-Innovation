<script setup>
import AppIcon from './AppIcon.vue'

const navItems = [
  { label: '智能推荐', to: '/', icon: 'home' },
  { label: '展台地图', to: '/map', icon: 'map' },
  { label: '全部技术', to: '/all', icon: 'list' },
]
</script>

<template>
  <aside class="side-nav">
    <div class="side-nav__top">
      <div class="side-nav__brand">
        <div class="side-nav__logo-wrap">
          <img class="side-nav__logo" src="../assets/img/logo.png" alt="" aria-hidden="true" />
        </div>
        <div class="side-nav__brand-text">
          <span>Innovation Expo</span>
          <span class="side-nav__year">2026</span>
        </div>
      </div>
      <nav class="side-nav__menu" aria-label="主导航">
        <router-link v-for="item in navItems" :key="item.to" :to="item.to" class="side-nav__item">
          <AppIcon :name="item.icon" :size="18" />
          <span>{{ item.label }}</span>
        </router-link>
      </nav>
    </div>

    <div class="side-nav__footer">
      <div class="side-nav__slogan">探索创新<br />连接未来</div>
    </div>
    <img class="side-nav__skyline" src="../assets/img/skyline.png" alt="" aria-hidden="true" />
  </aside>
</template>

<style scoped>
.side-nav {
  position: sticky;
  top: 0;
  height: 100vh;
  width: 224px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background:
    radial-gradient(circle at 18% 10%, rgba(92, 132, 255, 0.28) 0%, transparent 48%),
    radial-gradient(circle at 86% 82%, rgba(123, 92, 255, 0.34) 0%, transparent 50%),
    linear-gradient(180deg, #172566 0%, #0e1640 48%, #261f6b 100%);
  border-right: 1px solid rgba(255, 255, 255, 0.08);
  padding: 28px 16px 24px;
  overflow: hidden;
}

.side-nav__top {
  position: relative;
  z-index: 2;
}

.side-nav__brand {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  margin-bottom: 40px;
}

.side-nav__logo-wrap {
  display: flex;
  align-items: center;
  justify-content: center;
  filter: drop-shadow(0 0 18px rgba(96, 165, 250, 0.38));
}

.side-nav__logo {
  width: 62px;
  height: 54px;
  object-fit: contain;
  mix-blend-mode: screen;
}

.side-nav__brand-text {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  font-size: 14.5px;
  font-weight: 700;
  color: #eef2ff;
  letter-spacing: 0.8px;
  line-height: 1.3;
}

.side-nav__year {
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 3px;
  color: rgba(199, 210, 254, 0.82);
}

.side-nav__menu {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.side-nav__item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  border-radius: 13px;
  border: 1px solid transparent;
  color: #b7c3eb;
  text-decoration: none;
  font-size: 14.5px;
  font-weight: 500;
  transition: background 0.22s var(--ease-out), color 0.22s, border-color 0.22s, box-shadow 0.22s, transform 0.22s;
}

.side-nav__item:hover {
  background: rgba(255, 255, 255, 0.09);
  color: #ffffff;
}

/* 贴合示意图的蓝紫发光渐变胶囊激活态 */
.side-nav__item.router-link-exact-active,
.side-nav__item.router-link-active:not([href='/']) {
  background: linear-gradient(95deg, rgba(76, 111, 255, 0.94) 0%, rgba(123, 92, 255, 0.9) 100%);
  border-color: rgba(255, 255, 255, 0.24);
  color: #ffffff;
  font-weight: 600;
  box-shadow:
    0 8px 22px rgba(76, 111, 255, 0.4),
    inset 0 1px 0 rgba(255, 255, 255, 0.34);
}

.side-nav__footer {
  position: relative;
  z-index: 2;
  padding-bottom: 168px;
  text-align: center;
}

.side-nav__slogan {
  font-size: 15px;
  font-weight: 600;
  line-height: 1.85;
  letter-spacing: 1.6px;
  background: linear-gradient(90deg, #7dd3fc 0%, #a5b4fc 52%, #d8b4fe 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.side-nav__skyline {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  width: 100%;
  height: 184px;
  object-fit: cover;
  object-position: bottom;
  opacity: 0.9;
  pointer-events: none;
}

@media (max-height: 700px) {
  .side-nav__footer {
    padding-bottom: 120px;
  }

  .side-nav__skyline {
    height: 136px;
  }
}
</style>
