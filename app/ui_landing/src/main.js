import { createApp } from 'vue'
import App from './App.vue'
import i18next from 'i18next'
import I18NextVue from 'i18next-vue'
import LanguageDetector from 'i18next-browser-languagedetector'
import PrimeVue from 'primevue/config'
import { definePreset } from '@primeuix/themes'
import Nora from '@primeuix/themes/nora'
import { initCookieConsent } from './cookieConsent.js'
import 'primeicons/primeicons.css'
import './style.css'
import './christmas/christmas.css'

import enTranslation from './locales/en-US/translation.json'
import deTranslation from './locales/de-DE/translation.json'
import zhTranslation from './locales/zh-CN/translation.json'
import zhTwTranslation from './locales/zh-TW/translation.json'
import frTranslation from './locales/fr-FR/translation.json'
import jaTranslation from './locales/ja-JP/translation.json'
import koTranslation from './locales/ko-KR/translation.json'
import esTranslation from './locales/es-ES/translation.json'
import ptTranslation from './locales/pt-BR/translation.json'

import enPlans from './locales/en-US/plans.json'
import dePlans from './locales/de-DE/plans.json'
import zhPlans from './locales/zh-CN/plans.json'
import zhTwPlans from './locales/zh-TW/plans.json'
import frPlans from './locales/fr-FR/plans.json'
import jaPlans from './locales/ja-JP/plans.json'
import koPlans from './locales/ko-KR/plans.json'
import esPlans from './locales/es-ES/plans.json'
import ptPlans from './locales/pt-BR/plans.json'

const supportEmail = String(import.meta.env.VITE_SUPPORT_EMAIL || '').trim()
const modelTokensMonthlyUsd = String(import.meta.env.VITE_MODEL_TOKENS_MONTHLY_USD || '').trim()

i18next
  .use(LanguageDetector)
  .init({
      fallbackLng: 'en-US',
      returnNull: true,
      returnEmptyString: true,
      resources: {
        'en-US': { translation: enTranslation, plans: { items: enPlans } },
        'de-DE': { translation: deTranslation, plans: { items: dePlans } },
        'zh-CN': { translation: zhTranslation, plans: { items: zhPlans } },
        'zh-TW': { translation: zhTwTranslation, plans: { items: zhTwPlans } },
        'fr-FR': { translation: frTranslation, plans: { items: frPlans } },
        'ja-JP': { translation: jaTranslation, plans: { items: jaPlans } },
        'ko-KR': { translation: koTranslation, plans: { items: koPlans } },
        'es-ES': { translation: esTranslation, plans: { items: esPlans } },
        'pt-BR': { translation: ptTranslation, plans: { items: ptPlans } },
      },
      detection: {
        order: ['querystring', 'cookie', 'localStorage', 'navigator'],
        lookupQuerystring: 'lang',
        caches: ['localStorage', 'cookie'],
      },
      interpolation: {
        defaultVariables: { supportEmail, modelTokensMonthlyUsd },
      },
  })
  .then(() => initCookieConsent(i18next))

import ToastService from 'primevue/toastservice'
import Tooltip from 'primevue/tooltip'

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

createApp(App)
  .use(I18NextVue, { i18next })
  .use(PrimeVue, {
    theme: {
      preset: HighClawsThemePreset,
      options: { darkModeSelector: '.p-dark' },
    },
  })
  .use(ToastService)
  .directive('tooltip', Tooltip)
  .mount('#app')
