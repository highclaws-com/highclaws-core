import { createApp } from 'vue'
import App from './App.vue'
import i18next from 'i18next'
import I18NextVue from 'i18next-vue'
import LanguageDetector from 'i18next-browser-languagedetector'
import dayjs from 'dayjs'
import relativeTime from 'dayjs/plugin/relativeTime'
import localizedFormat from 'dayjs/plugin/localizedFormat'
import 'dayjs/locale/fr'
import 'dayjs/locale/ja'
import 'dayjs/locale/zh-cn'
import PrimeVue from 'primevue/config'
import ToastService from 'primevue/toastservice'
import ConfirmationService from 'primevue/confirmationservice'
import Tooltip from 'primevue/tooltip'
import { definePreset } from '@primeuix/themes'
import Nora from '@primeuix/themes/nora'
import 'primeicons/primeicons.css'
import './style.css'

import enTranslation from './locales/en/translation.json'
import zhTranslation from './locales/zh/translation.json'
import frTranslation from './locales/fr/translation.json'
import jaTranslation from './locales/ja/translation.json'

dayjs.extend(relativeTime)
dayjs.extend(localizedFormat)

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
        primary: { color: '{cyan.600}', hoverColor: '{cyan.700}', activeColor: '{cyan.800}' },
        highlight: { background: '{cyan.600}', focusBackground: '{cyan.700}' },
      },
      dark: {
        primary: { color: '{cyan.500}', hoverColor: '{cyan.400}', activeColor: '{cyan.300}' },
        highlight: { background: '{cyan.500}', focusBackground: '{cyan.400}' },
      },
    },
  },
})

const setDayjsLocale = (lng) => {
  if (!lng) return
  const normalizedLng = lng.toLowerCase().startsWith('zh') ? 'zh-cn' : lng
  dayjs.locale(normalizedLng)
}

i18next
  .use(LanguageDetector)
  .init({
    fallbackLng: 'en',
    resources: {
      en: { translation: enTranslation },
      zh: { translation: zhTranslation },
      fr: { translation: frTranslation },
      ja: { translation: jaTranslation },
    },
    detection: {
      order: ['querystring', 'cookie', 'localStorage', 'navigator'],
      lookupQuerystring: 'lang',
      caches: ['localStorage', 'cookie'],
    },
  })

const updateHtmlTitle = () => {
  document.title = i18next.t('app_title')
}

setDayjsLocale(i18next.language)
i18next.on('languageChanged', (lng) => {
  setDayjsLocale(lng)
  updateHtmlTitle()
})
updateHtmlTitle()

createApp(App)
  .use(I18NextVue, { i18next })
  .use(ToastService)
  .use(ConfirmationService)
  .directive('tooltip', Tooltip)
  .use(PrimeVue, {
    theme: {
      preset: HighClawsThemePreset,
      options: { darkModeSelector: '.p-dark' },
    },
  })
  .mount('#app')
