<template>
  <div class="app-container">
    <!-- Navbar -->
    <Toolbar class="header-glass">
      <template #start>
        <span class="text-xl font-bold">{{ title }}</span>
      </template>
      <template #end>
        <div class="actions-group">
          <Button
            :icon="isDark ? 'pi pi-sun' : 'pi pi-moon'"
            text
            rounded
            @click="toggleTheme"
          />

          <Button
            icon="pi pi-language"
            text
            rounded
            @click="onLangClick"
            aria-haspopup="true"
            aria-controls="lang_menu"
          />
          <Menu ref="langMenu" id="lang_menu" :model="langItems" :popup="true" />
        </div>
      </template>
    </Toolbar>

    <!-- Main Content -->
    <main class="main-container">
      <router-view />
    </main>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useTranslation } from 'i18next-vue'
import { usePrimeVue } from 'primevue/config'

// PrimeVue components
import Toolbar from 'primevue/toolbar'
import Button from 'primevue/button'
import Menu from 'primevue/menu'

const { i18next, t } = useTranslation()
const primevue = usePrimeVue()

const title = computed(() => {
  return t('console_title', 'Sandbox Console')
})

watch(() => i18next.language, () => {
  if (i18next.exists('primevue', { returnObjects: true })) {
    const pvLocale = t('primevue', { returnObjects: true })
    if (pvLocale && typeof pvLocale === 'object') {
      primevue.config.locale = { ...primevue.config.locale, ...pvLocale, aria: { ...primevue.config.locale?.aria, ...pvLocale.aria } }
    }
  }
}, { immediate: true })

// State
const isDark = ref(false)

// Language Menu
const langMenu = ref()
const langItems = [
  { label: 'English', command: () => i18next.changeLanguage('en') },
  { label: '中文', command: () => i18next.changeLanguage('zh') },
  { label: 'Français', command: () => i18next.changeLanguage('fr') },
  { label: '日本語', command: () => i18next.changeLanguage('ja') }
]

const onLangClick = (event) => {
  langMenu.value.toggle(event)
}

// Theme Logic
const applyTheme = (dark) => {
  const html = document.documentElement
  if (dark) {
    html.classList.add('p-dark')
  } else {
    html.classList.remove('p-dark')
  }
}

const toggleTheme = () => {
  isDark.value = !isDark.value
  applyTheme(isDark.value)
  localStorage.setItem('theme', isDark.value ? 'dark' : 'light')
}

onMounted(() => {
  const savedTheme = localStorage.getItem('theme')
  if (savedTheme === 'dark' || (!savedTheme && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
    isDark.value = true
  }
  applyTheme(isDark.value)
})
</script>

<style scoped>
/* Glass Effect Constants */
.header-glass {
  backdrop-filter: blur(12px);
  border: 1px solid color-mix(in srgb, var(--p-surface-200) 20%, transparent);
}

.p-dark .header-glass {
  border-color: color-mix(in srgb, var(--p-surface-700) 30%, transparent);
}

/* Header */
.header-glass {
  position: sticky;
  top: 0;
  width: 100%;
  background: color-mix(in srgb, var(--p-surface-0) 60%, transparent);
  border-radius: 0;
  z-index: 1000;
  padding: 0.5rem 1rem;
}

.p-dark .header-glass {
  background: color-mix(in srgb, var(--p-surface-900) 60%, transparent);
}

.actions-group {
  display: flex;
  align-items: center;
  gap: 1.5rem;
}

/* Main Layout */
.main-container {
  flex: 1;
  display: flex;
  justify-content: center;
  align-items: flex-start;
  padding: 2rem 1rem;
  width: 100%;
  max-width: 1200px;
  margin: 0 auto;
}

@media (max-width: 480px) {
  .actions-group {
    gap: 0.75rem;
  }
}
</style>
