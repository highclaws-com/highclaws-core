import { createApp } from 'vue'
import i18next from 'i18next'
import I18NextVue from 'i18next-vue'
import LanguageDetector from 'i18next-browser-languagedetector'
import App from './App.vue'

import PrimeVue from 'primevue/config'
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
import './main.css'

import enTranslation from './locales/en-US/translation.json'
import deTranslation from './locales/de-DE/translation.json'
import frTranslation from './locales/fr-FR/translation.json'
import zhTranslation from './locales/zh-CN/translation.json'
import zhTwTranslation from './locales/zh-TW/translation.json'
import jaTranslation from './locales/ja-JP/translation.json'
import koTranslation from './locales/ko-KR/translation.json'
import esTranslation from './locales/es-ES/translation.json'
import ptTranslation from './locales/pt-BR/translation.json'

i18next
  .use(LanguageDetector)
  .init({
    fallbackLng: 'en-US',
    resources: {
      'en-US': { translation: enTranslation },
      'de-DE': { translation: deTranslation },
      'fr-FR': { translation: frTranslation },
      'zh-CN': { translation: zhTranslation },
      'zh-TW': { translation: zhTwTranslation },
      'ja-JP': { translation: jaTranslation },
      'ko-KR': { translation: koTranslation },
      'es-ES': { translation: esTranslation },
      'pt-BR': { translation: ptTranslation }
    },
    detection: {
      order: ['querystring', 'cookie', 'localStorage', 'navigator'],
      lookupQuerystring: 'lang',
      caches: ['localStorage', 'cookie'],
      cookieOptions: { path: '/', sameSite: 'strict' }
    },
    interpolation: {
      escapeValue: false // not needed for vue as it escapes by default
    }
  })

const app = createApp(App)
app.use(I18NextVue, { i18next })
app.use(PrimeVue, {
    theme: {
        preset: HighClawsThemePreset,
        options: {
            darkModeSelector: '.p-dark',
        }
    }
})
app.mount('#app')
