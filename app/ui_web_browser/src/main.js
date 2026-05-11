import { createApp } from 'vue'
import PrimeVue from 'primevue/config'
import { definePreset } from '@primeuix/themes'
import Nora from '@primeuix/themes/nora'
import i18next from 'i18next'
import I18NextVue from 'i18next-vue'
import LanguageDetector from 'i18next-browser-languagedetector'
import 'primeicons/primeicons.css'
import './style.css'
import App from './App.vue'
import enTranslation from './locales/en/translation.json'
import zhTranslation from './locales/zh/translation.json'
import frTranslation from './locales/fr/translation.json'
import jaTranslation from './locales/ja/translation.json'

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

i18next
  .use(LanguageDetector)
  .init({
    fallbackLng: 'en',
    resources: {
      en: { translation: enTranslation },
      zh: { translation: zhTranslation },
      fr: { translation: frTranslation },
      ja: { translation: jaTranslation }
    },
    detection: {
      order: ['querystring', 'cookie', 'localStorage', 'navigator'],
      lookupQuerystring: 'lang',
      caches: ['localStorage', 'cookie']
    }
  })

document.title = i18next.t('browser_title')
i18next.on('languageChanged', () => {
  document.title = i18next.t('browser_title')
})

createApp(App)
  .use(I18NextVue, { i18next })
  .use(PrimeVue, {
    theme: {
      preset: HighClawsThemePreset,
      options: {
        darkModeSelector: '.p-dark'
      }
    }
  })
  .mount('#app')
