<template>
  <div class="app-container">
    <!-- Navbar -->
    <Toolbar class="header-glass">
      <template #start>
        <Button
          as="a"
          href="/"
          text
          rounded
          :aria-label="t('homepage')"
          v-tooltip.bottom="t('homepage')"
        >
          <img :src="siteLogo" class="site-logo" alt="" />
        </Button>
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
    <main class="login-container">
      <div class="login-box">

        <!-- Cute Claw -->
        <div class="claw-wrapper" :class="clawStateClass">
          <img :src="clawImage" class="claw-img" :alt="$t('claw_alt')" />
        </div>

        <!-- Login Card -->
        <Card class="card-glass">
          <template #title>
            {{ actionTitle }}
          </template>
          <template #content>
            <router-view
              @claw-focus="handleClawFocus"
              @claw-blur="handleClawBlur"
            />
          </template>
        </Card>
      </div>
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
import Card from 'primevue/card'
import Tooltip from 'primevue/tooltip'
import { useRoute } from 'vue-router'

const vTooltip = Tooltip

const { i18next, t } = useTranslation()
const route = useRoute()
const primevue = usePrimeVue()

// Assets
// Same logo as the ui_landing toolbar, for visual consistency
import siteLogo from '@/assets/highclaws-icon.png'
import clawNormalImage from '@/assets/cute-claw-normal.png'
import clawUsernameImage from '@/assets/cute-claw-username.png'
import clawPasswordImage from '@/assets/cute-claw-password.png'

// Begin loading every pose during setup instead of waiting until it is displayed.
const clawImagePreloaders = [
  clawNormalImage,
  clawUsernameImage,
  clawPasswordImage
].map((src) => {
  const image = new Image()
  image.decoding = 'async'
  image.fetchPriority = 'high'
  image.src = src
  return image
})

const clawImage = ref(clawNormalImage)
const clawStateClass = ref('claw-normal')

const actionTitle = computed(() => {
  if (route.name === 'Code') return t('code')
  const action = route.params.action || 'login'
  if (action === 'change' && route.name === 'EmailVerify') return t('change_email')
  return t(action)
})

watch(actionTitle, (newTitle) => {
  if (newTitle) {
    document.title = newTitle
  }
}, { immediate: true })

watch(() => i18next.language, () => {
  if (i18next.exists('primevue', { returnObjects: true })) {
    const pvLocale = t('primevue', { returnObjects: true })
    if (pvLocale && typeof pvLocale === 'object') {
      primevue.config.locale = { ...primevue.config.locale, ...pvLocale, aria: { ...primevue.config.locale?.aria, ...pvLocale.aria } }
    }
  }
}, { immediate: true })


const handleClawFocus = (field) => {
  if (field === 'username') {
    clawImage.value = clawUsernameImage
    clawStateClass.value = 'claw-username'
  } else if (field === 'password') {
    clawImage.value = clawPasswordImage
    clawStateClass.value = 'claw-password'
  }
}

const handleClawBlur = () => {
  clawImage.value = clawNormalImage
  clawStateClass.value = 'claw-normal'
}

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

onMounted(async () => {
  const savedTheme = localStorage.getItem('theme')
  if (savedTheme === 'dark' || (!savedTheme && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
    isDark.value = true
  }
  applyTheme(isDark.value)
})
</script>

<style scoped>
/* Glass Effect Constants */
.header-glass, .card-glass {
  backdrop-filter: blur(12px);
  border: 1px solid color-mix(in srgb, var(--p-surface-200) 20%, transparent);
}

.p-dark .header-glass, .p-dark .card-glass {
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

/* Same size as the ui_landing toolbar logo (w-6 h-6) */
.site-logo {
  width: 1.5rem;
  height: 1.5rem;
}

/* Main Layout */
.login-container {
  flex: 1;
  display: flex;
  justify-content: center;
  align-items: center;
  padding: 4.5rem 1rem;
}

.login-box {
  width: 100%;
  max-width: 420px;
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 0;
}

/* Claw Positioning */
.claw-wrapper {
  position: absolute;
  left: 70%;
  transform: translateX(-50%);
  z-index: 99;
  display: flex;
  justify-content: center;
}

.claw-normal, .claw-username {
  top: -82px;
}

.claw-password {
  top: -89px;
}

.claw-img {
  width: 120px;
  height: auto;
  transition: transform 0.3s cubic-bezier(0.175, 0.885, 0.32, 1.275);
}

.claw-img:hover {
  transform: scale(1.05);
}

/* Card Styling */
.card-glass {
  background: color-mix(in srgb, var(--p-surface-0) 70%, transparent);
  box-shadow: 0 15px 35px rgba(0, 0, 0, 0.2);
  border-radius: 1.5rem;
  overflow: visible;
  padding: 1rem;
}

.p-dark .card-glass {
  background: color-mix(in srgb, var(--p-surface-900) 70%, transparent);
}

/* Mobile Responsive Adjustments */
@media (max-width: 480px) {
  .login-container {
    align-items: flex-start;
    padding-top: 4.5rem;
  }

  .login-box {
    max-width: 100%;
  }

  .card-glass {
    border-radius: 1rem;
    padding: 0.5rem;
  }

  .claw-img {
    width: 110px;
  }

  .claw-normal, .claw-username {
    top: -75px;
  }

  .claw-password {
    top: -82px;
  }

  .actions-group {
    gap: 0.75rem;
  }
}
</style>
