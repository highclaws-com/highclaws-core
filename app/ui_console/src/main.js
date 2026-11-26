import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import SandboxView from './SandboxView.vue'
import AccountView from './AccountView.vue'
import ConnectorsView from './ConnectorsView.vue'
import GetStartedView from './GetStartedView.vue'

import i18next from 'i18next'
import I18NextVue from 'i18next-vue'
import LanguageDetector from 'i18next-browser-languagedetector'

import dayjs from 'dayjs'
import relativeTime from 'dayjs/plugin/relativeTime'
import 'dayjs/locale/de'
import 'dayjs/locale/es'
import 'dayjs/locale/fr'
import 'dayjs/locale/ja'
import 'dayjs/locale/ko'
import 'dayjs/locale/pt-br'
import 'dayjs/locale/zh-cn'
import 'dayjs/locale/zh-tw'

dayjs.extend(relativeTime)

import PrimeVue from 'primevue/config'
import ToastService from 'primevue/toastservice'
import { definePreset } from '@primeuix/themes'
import Nora from '@primeuix/themes/nora'
import 'primeicons/primeicons.css'

const HighClawsThemePreset = definePreset(Nora, {
    semantic: {
        primary: {
            300: '{cyan.300}',
            400: '{cyan.400}',
            500: '{cyan.500}',
            600: '{cyan.600}',
            700: '{cyan.700}',
            800: '{cyan.800}',
        },
        colorScheme: {
            light: {
                primary: {
                    color: '{cyan.600}',
                    hoverColor: '{cyan.700}',
                    activeColor: '{cyan.800}'
                },
                highlight: {
                    background: '{cyan.600}',
                    focusBackground: '{cyan.700}'
                }
            },
            dark: {
                primary: {
                    color: '{cyan.500}',
                    hoverColor: '{cyan.400}',
                    activeColor: '{cyan.300}'
                },
                highlight: {
                    background: '{cyan.500}',
                    focusBackground: '{cyan.400}'
                }
            }
        }
    }
})

import './style.css'

import enTranslation from './locales/en-US/translation.json'
import deTranslation from './locales/de-DE/translation.json'
import zhTranslation from './locales/zh-CN/translation.json'
import zhTwTranslation from './locales/zh-TW/translation.json'
import frTranslation from './locales/fr-FR/translation.json'
import jaTranslation from './locales/ja-JP/translation.json'
import koTranslation from './locales/ko-KR/translation.json'
import esTranslation from './locales/es-ES/translation.json'
import ptTranslation from './locales/pt-BR/translation.json'
import tutorialTranslation from '../tutorial/translate.json'

const routes = [
  { path: '/', redirect: () => localStorage.getItem('highclaws.get-started.complete') === 'true' ? '/sandbox' : '/get-started' },
  { path: '/get-started', name: 'GetStarted', component: GetStartedView },
  { path: '/sandbox', name: 'Sandbox', component: SandboxView },
  { path: '/account', name: 'Account', component: AccountView },
  { path: '/connectors', name: 'Connectors', component: ConnectorsView },
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    beforeEnter: () => {
      window.location.href = '/404'
    }
  }
]

const router = createRouter({
  history: createWebHistory(import.meta.env.VITE_UI_BASE || '/'),
  routes
})

// i18next Setup
i18next
  .use(LanguageDetector)
  .init({
    fallbackLng: 'en-US',
    resources: {
      'en-US': { translation: enTranslation, tutorial: { name: tutorialTranslation['en-US'] } },
      'de-DE': { translation: deTranslation, tutorial: { name: tutorialTranslation['de-DE'] } },
      'zh-CN': { translation: zhTranslation, tutorial: { name: tutorialTranslation['zh-CN'] } },
      'zh-TW': { translation: zhTwTranslation, tutorial: { name: tutorialTranslation['zh-TW'] } },
      'fr-FR': { translation: frTranslation, tutorial: { name: tutorialTranslation['fr-FR'] } },
      'ja-JP': { translation: jaTranslation, tutorial: { name: tutorialTranslation['ja-JP'] } },
      'ko-KR': { translation: koTranslation, tutorial: { name: tutorialTranslation['ko-KR'] } },
      'es-ES': { translation: esTranslation, tutorial: { name: tutorialTranslation['es-ES'] } },
      'pt-BR': { translation: ptTranslation, tutorial: { name: tutorialTranslation['pt-BR'] } }
    },
    detection: {
      order: ['querystring', 'cookie', 'localStorage', 'navigator'],
      lookupQuerystring: 'lang',
      caches: ['localStorage', 'cookie'],
    }
  })

const setDayjsLocale = (lng) => {
  if (!lng) return
  const dayjsLocaleByAppLocale = {
    'de-DE': 'de',
    'zh-CN': 'zh-cn',
    'zh-TW': 'zh-tw',
    'fr-FR': 'fr',
    'ja-JP': 'ja',
    'ko-KR': 'ko',
    'es-ES': 'es',
    'pt-BR': 'pt-br'
  }
  dayjs.locale(dayjsLocaleByAppLocale[lng] || 'en')
}
setDayjsLocale(i18next.language)

const updateHtmlTitle = () => {
  const routeName = router.currentRoute.value.name
  if (routeName) {
    document.title = i18next.t(`${routeName.toLowerCase()}_route_title`)
  } else {
    document.title = i18next.t('console_title')
  }
}

router.afterEach(() => {
  updateHtmlTitle()
})

i18next.on('languageChanged', (lng) => {
  setDayjsLocale(lng)
  updateHtmlTitle()
})

updateHtmlTitle()

const app = createApp(App)

app.config.globalProperties.$timeAgo = (date) => {
  if (!date) return ''
  return dayjs(date).fromNow()
}

app.use(router)
app.use(I18NextVue, { i18next })
app.use(ToastService)
app.use(PrimeVue, {
    theme: {
        preset: HighClawsThemePreset,
        options: {
            darkModeSelector: '.p-dark',
        }
    },
    locale: {
        emptyMessage: '',
        emptyFilterMessage: ''
    }
})

app.mount('#app')
