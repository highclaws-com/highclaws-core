<template>
  <div class="app-container">
    <!-- Drawer Sidebar -->
    <Drawer v-model:visible="drawerVisible" :modal="false" position="left">
      <template #container="{ closeCallback }">
        <div class="drawer-content">
          <div class="drawer-header">
            <span class="text-xl font-bold">{{ $t('console_title') }}</span>
            <Button icon="pi pi-times" text rounded @click="closeCallback" />
          </div>
          <Menu :model="navItems" class="drawer-menu" />
        </div>
      </template>
    </Drawer>

    <!-- Navbar -->
    <Toolbar class="header-glass">
      <template #start>
        <Button
          icon="pi pi-bars"
          text
          rounded
          @click="drawerVisible = !drawerVisible"
          class="mr-2"
        />
        <span class="reflected-section-title">{{ title }}</span>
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
import { useRouter, useRoute } from 'vue-router'
import { useTranslation } from 'i18next-vue'
import { usePrimeVue } from 'primevue/config'

import Toolbar from 'primevue/toolbar'
import Button from 'primevue/button'
import Menu from 'primevue/menu'
import Drawer from 'primevue/drawer'

const { i18next, t } = useTranslation()
const primevue = usePrimeVue()
const router = useRouter()
const route = useRoute()

const title = computed(() => {
  const routeName = route.name
  if (routeName) {
    return t(`${routeName.toLowerCase()}_route_title`)
  }
  return t('console_title')
})

watch(() => i18next.language, () => {
  if (i18next.exists('primevue', { returnObjects: true })) {
    const pvLocale = t('primevue', { returnObjects: true })
    if (pvLocale && typeof pvLocale === 'object') {
      primevue.config.locale = {
        ...primevue.config.locale,
        ...pvLocale,
        aria: {
          ...primevue.config.locale?.aria,
          ...pvLocale.aria
        }
      }
    }
  }
}, { immediate: true })

// Drawer
const drawerVisible = ref(false)

const navItems = computed(() => [
  { label: t('get_started.nav'), icon: 'pi pi-compass', command: () => { router.push('/get-started'); drawerVisible.value = false }, class: route.path === '/get-started' ? 'p-menuitem-active' : '' },
  { label: t('sandbox'), icon: 'pi pi-server', command: () => { router.push('/sandbox'); drawerVisible.value = false }, class: route.path === '/sandbox' ? 'p-menuitem-active' : '' },
  { label: t('connect'), icon: 'pi pi-link', command: () => { router.push('/connectors'); drawerVisible.value = false }, class: route.path === '/connectors' ? 'p-menuitem-active' : '' },
  { label: t('account'), icon: 'pi pi-user', command: () => { router.push('/account'); drawerVisible.value = false }, class: route.path === '/account' ? 'p-menuitem-active' : '' },
])

// State
const isDark = ref(false)

// Language Menu
const langMenu = ref()
const langItems = [
  { label: 'English', command: () => i18next.changeLanguage('en-US') },
  { label: 'Deutsch', command: () => i18next.changeLanguage('de-DE') },
  { label: 'Français', command: () => i18next.changeLanguage('fr-FR') },
  { label: '简体中文', command: () => i18next.changeLanguage('zh-CN') },
  { label: '繁體中文', command: () => i18next.changeLanguage('zh-TW') },
  { label: '日本語', command: () => i18next.changeLanguage('ja-JP') },
  { label: '한국어', command: () => i18next.changeLanguage('ko-KR') },
  { label: 'Español', command: () => i18next.changeLanguage('es-ES') },
  { label: 'Português', command: () => i18next.changeLanguage('pt-BR') }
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
  const queryTheme = new URLSearchParams(window.location.search).get('theme')
  if (queryTheme === 'dark' || queryTheme === 'light') {
    localStorage.setItem('theme', queryTheme)
    isDark.value = queryTheme === 'dark'
  } else {
    const savedTheme = localStorage.getItem('theme')
    isDark.value = savedTheme === 'dark' || (!savedTheme && window.matchMedia('(prefers-color-scheme: dark)').matches)
  }
  applyTheme(isDark.value)
})
</script>

<style scoped>
/* Drawer */
.drawer-content {
  display: flex;
  flex-direction: column;
  height: 100%;
}

.drawer-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 1rem;
  border-bottom: 1px solid var(--p-surface-200);
}

.p-dark .drawer-header {
  border-color: var(--p-surface-700);
}

.drawer-menu {
  border: none;
  width: 100%;
}

/* Glass Effect */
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

.mr-2 {
  margin-right: 0.5rem;
}

/* Same as ui_landing's section title (text-xl font-bold text-orange-600 + highlight) */
.reflected-section-title {
  font-size: 1.25rem;
  line-height: 1.75rem;
  font-weight: 700;
  color: var(--p-orange-600);
  letter-spacing: 0.01em;
  padding: 0 0.08em;
  background: linear-gradient(
    to top,
    rgb(234 88 12 / 0.16) 0 42%,
    transparent 42% 100%
  );
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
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

<style>
.p-toast.p-toast-top-right,
.p-toast.p-toast-top-left,
.p-toast.p-toast-top-center {
  top: 4.5rem;
  z-index: 1100;
}

@media (max-width: 640px) {
  .p-toast {
    left: 0.75rem !important;
    right: 0.75rem !important;
    width: auto !important;
    max-width: calc(100vw - 1.5rem);
  }
}
</style>
