<script setup>
const navItems = [
  { label: '智能推荐', to: '/', icon: 'M3 11.5 12 4l9 7.5M5.5 10.5V20h13v-9.5' },
  { label: '展台地图', to: '/map', icon: 'M12 21s-6.5-5.4-6.5-10.2A6.5 6.5 0 0 1 12 4a6.5 6.5 0 0 1 6.5 6.8C18.5 15.6 12 21 12 21zM12 12.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4z' },
  { label: '全部技术', to: '/all', icon: 'M4 6h16M4 12h16M4 18h10' },
  { label: '我的收藏', to: '/favorites', icon: 'M12 4l2.4 4.9 5.4.8-3.9 3.8.9 5.4-4.8-2.5-4.8 2.5.9-5.4L4.2 9.7l5.4-.8z' },
  { label: '关于我们', to: '/about', icon: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 8h.01M11 12h1v5h1' },
]
</script>

<template>
  <aside class="side-nav">
    <div class="side-nav__brand">
      <img class="side-nav__logo" src="../assets/img/logo.png" alt="" aria-hidden="true" />
      <div class="side-nav__brand-text">Innovation Expo<br />2026</div>
    </div>
    <nav class="side-nav__menu">
      <router-link v-for="item in navItems" :key="item.to" :to="item.to" class="side-nav__item">
        <svg viewBox="0 0 24 24" class="side-nav__icon" aria-hidden="true">
          <path :d="item.icon" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
        {{ item.label }}
      </router-link>
    </nav>
    <div class="side-nav__slogan">探索创新<br />连接未来</div>
    <img class="side-nav__skyline" src="../assets/img/skyline.png" alt="" aria-hidden="true" />
  </aside>
</template>

<style scoped>
.side-nav {
  position: sticky;
  top: 0;
  height: 100vh;
  width: 220px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  background: linear-gradient(180deg, #1b2a6b 0%, var(--bg) 45%, #3b2a86 100%);
  border-right: 1px solid rgba(255, 255, 255, 0.08);
  padding: 28px 16px 20px;
  overflow: hidden;
}

.side-nav__skyline {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  width: 100%;
  height: 195px;
  object-fit: cover;
  object-position: bottom;
  pointer-events: none;
}

.side-nav__brand {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  margin-bottom: 40px;
}

.side-nav__logo {
  width: 64px;
  height: 56px;
  object-fit: contain;
  mix-blend-mode: screen;
}

.side-nav__brand-text {
  text-align: center;
  font-size: 15px;
  font-weight: 700;
  color: #dfe6ff;
  letter-spacing: 1px;
  line-height: 1.4;
}

.side-nav__menu {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.side-nav__item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 13px 16px;
  border-radius: 12px;
  color: #b9c2ea;
  text-decoration: none;
  font-size: 15px;
  transition: background 0.2s, color 0.2s;
}

.side-nav__icon {
  width: 18px;
  height: 18px;
  flex-shrink: 0;
}

.side-nav__item:hover {
  background: rgba(255, 255, 255, 0.08);
  color: #ffffff;
}

.side-nav__item.router-link-active {
  background: rgba(255, 255, 255, 0.92);
  color: #2b3a8f;
  font-weight: 600;
  box-shadow: 0 4px 14px rgba(76, 111, 255, 0.35);
}

.side-nav__slogan {
  position: relative;
  z-index: 1;
  margin-top: auto;
  margin-bottom: 215px;
  font-size: 15px;
  font-weight: 600;
  line-height: 1.9;
  text-align: center;
  background: linear-gradient(90deg, #6ea8ff, #b18cff);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
</style>
