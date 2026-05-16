<template>
  <div class="app-container" @click="handleAppClick">
    <Toast />
    <ConfirmDialog />

    <Toolbar class="header-glass">
      <template #start>
        <div class="title-block">
          <i class="pi pi-folder" />
          <span class="toolbar-title">{{ t('app_title') }}</span>
        </div>
      </template>
      <template #center>
        <SearchBar />
      </template>
      <template #end>
        <div class="actions-group">
          <Button
            :icon="isDark ? 'pi pi-sun' : 'pi pi-moon'"
            text
            rounded
            :aria-label="isDark ? t('light_mode') : t('dark_mode')"
            @click="toggleTheme"
          />
          <Button icon="pi pi-language" text rounded :aria-label="t('language')" @click="onLangClick" />
          <Menu ref="langMenu" :model="langItems" :popup="true" />
        </div>
      </template>
    </Toolbar>

    <main class="main-container">
      <router-view />
    </main>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { usePrimeVue } from 'primevue/config'
import { useTranslation } from 'i18next-vue'
import Button from 'primevue/button'
import ConfirmDialog from 'primevue/confirmdialog'
import Menu from 'primevue/menu'
import Toast from 'primevue/toast'
import Toolbar from 'primevue/toolbar'
import SearchBar from './components/SearchBar.vue'

const { i18next, t } = useTranslation()
const primevue = usePrimeVue()
const isDark = ref(false)
const langMenu = ref()

const langItems = [
  { label: 'English', command: () => i18next.changeLanguage('en') },
  { label: '中文', command: () => i18next.changeLanguage('zh') },
  { label: 'Français', command: () => i18next.changeLanguage('fr') },
  { label: '日本語', command: () => i18next.changeLanguage('ja') },
]

watch(() => i18next.language, () => {
  if (i18next.exists('primevue', { returnObjects: true })) {
    const pvLocale = t('primevue', { returnObjects: true })
    if (pvLocale && typeof pvLocale === 'object') {
      primevue.config.locale = { ...primevue.config.locale, ...pvLocale, aria: { ...primevue.config.locale?.aria, ...pvLocale.aria } }
    }
  }
}, { immediate: true })

const onLangClick = (event) => langMenu.value.toggle(event)

const handleAppClick = () => {
  // Fire a global custom event that FileBrowser can listen to
  document.dispatchEvent(new CustomEvent('app-background-click'))
}

const applyTheme = (dark) => {
  document.documentElement.classList.toggle('p-dark', dark)
}

const toggleTheme = () => {
  isDark.value = !isDark.value
  applyTheme(isDark.value)
  localStorage.setItem('theme', isDark.value ? 'dark' : 'light')
}

onMounted(() => {
  const savedTheme = localStorage.getItem('theme')
  isDark.value = savedTheme === 'dark' || (!savedTheme && window.matchMedia('(prefers-color-scheme: dark)').matches)
  applyTheme(isDark.value)
})
</script>

<style scoped>
.header-glass {
  position: sticky;
  top: 0;
  z-index: 1000;
  width: 100%;
  padding: 0.5rem 1rem;
  border-radius: 0;
  background: color-mix(in srgb, var(--p-surface-0) 60%, transparent);
  border: 1px solid color-mix(in srgb, var(--p-surface-200) 20%, transparent);
  backdrop-filter: blur(12px);
}

.p-dark .header-glass {
  background: color-mix(in srgb, var(--p-surface-900) 60%, transparent);
  border-color: color-mix(in srgb, var(--p-surface-700) 30%, transparent);
}


.title-block {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.title-block i {
  font-size: 1.5rem;
  color: var(--p-primary-500);
}

.actions-group {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.main-container {
  width: 100%;
  max-width: 1220px;
  margin: 0 auto;
  padding: 1.25rem;
}

@media (max-width: 640px) {
  .header-glass {
    padding: 0.5rem;
  }

  .header-glass :deep(.p-toolbar) {
    flex-wrap: nowrap;
  }

  .header-glass :deep(.p-toolbar-center) {
    flex: 1 1 auto;
    min-width: 0;
  }

  .header-glass :deep(.p-toolbar-end) {
    flex: 0 0 auto;
  }

  .title-block {
    display: none;
  }

  .actions-group {
    gap: 0.25rem;
  }

  .main-container {
    padding: 0.75rem;
  }
}
</style>
