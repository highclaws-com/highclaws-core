<template>
  <div class="app-container" :data-layout-debug="isLayoutDebug || undefined">
    <Toolbar class="header-glass">
      <template #end>
        <div class="actions-group">
          <Button
            :icon="isDark ? 'pi pi-sun' : 'pi pi-moon'"
            text
            rounded
            aria-label="Toggle Theme"
            @click="toggleTheme"
          />

          <Button
            icon="pi pi-language"
            text
            rounded
            aria-label="Language"
            aria-haspopup="true"
            aria-controls="lang_menu"
            @click="onLangClick"
          />
          <Menu ref="langMenu" id="lang_menu" :model="langItems" :popup="true" />
        </div>
      </template>
    </Toolbar>

    <main class="notice-container">
      <div class="image-wrapper">
        <img :src="constructionImage" :alt="$t('translation:title')" class="error-image" />
      </div>

      <div class="notice-box">
        <p>{{ $t('translation:maintenance_notice') }}</p>
        <small v-if="supportEmail" class="support-line">
          {{ $t('translation:support') }}
          <a :href="`mailto:${supportEmail}`">{{ supportEmail }}</a>
        </small>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted, computed, watch } from 'vue'
import { useTranslation } from 'i18next-vue'
import Toolbar from 'primevue/toolbar'
import Button from 'primevue/button'
import Menu from 'primevue/menu'
import constructionImage from './assets/construction.png'

const { i18next, t } = useTranslation()
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const supportEmail = String(import.meta.env.VITE_SUPPORT_EMAIL || '').trim()
const isDark = ref(false)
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

const pageTitle = computed(() => t('translation:title'))

watch(pageTitle, (newTitle) => {
  if (newTitle) {
    document.title = newTitle
  }
}, { immediate: true })

// Apply or remove the .p-dark class on <html> to match ui_login behaviour
const applyTheme = (dark) => {
  const html = document.documentElement
  if (dark) {
    html.classList.add('p-dark')
  } else {
    html.classList.remove('p-dark')
  }
}

onMounted(() => {
  // Priority: ?theme= querystring > localStorage > OS preference
  const params = new URLSearchParams(window.location.search)
  const queryTheme = params.get('theme')

  if (queryTheme === 'dark') {
    isDark.value = true
    localStorage.setItem('theme', 'dark')
  } else if (queryTheme === 'light') {
    isDark.value = false
    localStorage.setItem('theme', 'light')
  } else {
    const savedTheme = localStorage.getItem('theme')
    const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches
    isDark.value = savedTheme === 'dark' || (!savedTheme && prefersDark)
  }

  applyTheme(isDark.value)
})

const toggleTheme = () => {
  isDark.value = !isDark.value
  localStorage.setItem('theme', isDark.value ? 'dark' : 'light')
  applyTheme(isDark.value)
}

const onLangClick = (event) => {
  langMenu.value.toggle(event)
}
</script>

<style scoped>
.header-glass {
  backdrop-filter: blur(12px);
  border: 1px solid color-mix(in srgb, var(--p-surface-200) 20%, transparent);
}

.p-dark .header-glass {
  border-color: color-mix(in srgb, var(--p-surface-700) 30%, transparent);
}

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

.notice-container {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  width: 100%;
  margin: 0 auto;
  padding: 4.5rem 1.5rem;
  text-align: center;
  box-sizing: border-box;
}

.image-wrapper {
  width: 100%;
  max-width: 600px;
  margin-bottom: 0.5rem;
}

.error-image {
  max-width: 100%;
  height: auto;
  display: block;
  margin: 0 auto;
}

.notice-box {
  width: 100%;
  padding: 0.5rem 1.5rem 1rem;
  box-sizing: border-box;
}
.notice-box p {
  margin: 0 0 1rem 0;
  font-weight: 500;
  color: var(--p-surface-900);
  font-size: 1.1rem;
  white-space: pre-line;
}

.p-dark .notice-box p {
  color: var(--p-surface-0);
}

.support-line {
  display: block;
  margin: -0.25rem 0 1rem;
  color: var(--p-surface-700);
  font-size: 0.8rem;
}

.support-line a {
  color: inherit;
}

.p-dark .support-line {
  color: var(--p-surface-300);
}

@media (max-width: 480px) {
  .notice-container {
    align-items: flex-start;
    padding-top: 4.5rem;
  }

  .notice-box p {
    font-size: 1rem;
  }

  .actions-group {
    gap: 0.75rem;
  }
}
</style>
