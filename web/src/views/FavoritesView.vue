<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { fetchBooths, fetchTechs } from '../api'
import { useFavorites } from '../stores/favorites'
import TechCard from '../components/TechCard.vue'

const router = useRouter()
const favorites = useFavorites()

const allTechs = ref([])
const boothNameById = ref({})

onMounted(async () => {
  const [techs, booths] = await Promise.all([fetchTechs(), fetchBooths()])
  allTechs.value = techs
  boothNameById.value = Object.fromEntries(booths.map((b) => [b.id, b.name]))
})

const favCards = computed(() =>
  favorites.ids
    .map((id) => allTechs.value.find((tech) => tech.id === id))
    .filter(Boolean)
    .map((tech) => ({
      tech_id: tech.id,
      name: tech.name,
      tags: tech.tags,
      summary: tech.summary,
      booth_id: tech.booth_id,
      booth_name: boothNameById.value[tech.booth_id] || '',
      department: tech.department,
    })),
)
</script>

<template>
  <div class="favorites">
    <h1>我的收藏</h1>

    <div v-if="favCards.length === 0" class="favorites__empty">
      还没有收藏,去首页看看推荐吧
    </div>

    <div v-else class="favorites__list">
      <TechCard
        v-for="card in favCards"
        :key="card.tech_id"
        :card="card"
        @detail="(id) => router.push('/tech/' + id)"
      />
    </div>
  </div>
</template>

<style scoped>
.favorites {
  max-width: 900px;
}

.favorites h1 {
  color: #ffffff;
  font-size: 24px;
  margin-bottom: 20px;
}

.favorites__empty {
  background: rgba(255, 255, 255, 0.06);
  border-radius: 16px;
  padding: 48px;
  text-align: center;
  color: #9fb0ea;
  font-size: 15px;
}

.favorites__list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
</style>
