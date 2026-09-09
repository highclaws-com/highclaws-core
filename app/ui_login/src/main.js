import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import EmailVerify from './EmailVerify.vue'
import EmailPassword from './EmailPassword.vue'
import OAuth2 from './OAuth2.vue'
import EmailPasswordAndOAuth2 from './EmailPasswordAndOAuth2.vue'
import Code from './Code.vue'

import i18next from 'i18next'
import I18NextVue from 'i18next-vue'
import LanguageDetector from 'i18next-browser-languagedetector'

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
import './style.css'

import enTranslation from './locales/en-US/translation.json'
import deTranslation from './locales/de-DE/translation.json'
import frTranslation from './locales/fr-FR/translation.json'
import zhTranslation from './locales/zh-CN/translation.json'
import zhTwTranslation from './locales/zh-TW/translation.json'
import jaTranslation from './locales/ja-JP/translation.json'
import koTranslation from './locales/ko-KR/translation.json'
import esTranslation from './locales/es-ES/translation.json'
import ptTranslation from './locales/pt-BR/translation.json'

/*
 * Legend:                             Login               ROUTE MAP & STATES
 *  [⛲] = Public Route                  |
 *  [🔒] = Requires Auth                 v                      +-----------------------------+
 *                          +-----> [⛲] /login -->- Redirect ->|________Privite_Zone_________|
 *                          ^ (/login/{password,oauth2}           v v                        v
 *                          |                           +---------+ |                        |
 *     Registration     Redirect    Forgot Password     |   Change Login Email      Bind OAuth2 Account
 *   [⛲] /signup/email     |     [⛲] /signin/email    |  [🔒] /change/email       [🔒] /bind/oauth2
 *        |                 |            |              |           |
 *        v                 ^            v              v           v
 *   [🔒] /signup/password  |   [🔒] /change/password --+           |
 *        |                 |            |                          |
 *        +->------>--------^------<-----+----<-------<-------<-----+
 */
const routes = [
  {
    path: '/code',
    name: 'Code',
    component: Code
  },
  {
    path: '/:action(login)',
    name: 'EmailPasswordAndOAuth2',
    component: EmailPasswordAndOAuth2
  },
  {
    /*
     * Flow Differences:
     * - signup: Calls /auth/login (method: email_and_verify), redirects to /signup/password
     * - signin: Calls /auth/login (method: email_and_verify), redirects to /change/password
     * - change: Calls /auth/bind (method: email), redirects directly to `next` URL
     */
    path: '/:action(signup|signin|change)/email',
    name: 'EmailVerify',
    component: EmailVerify
  },
  {
    /*
     * Flow Differences:
     * - Both signup & change routes share identical core logic,
     *   both exist only for semantic understanding.
     */
    path: '/:action(signup|change)/password',
    name: 'EmailPassword',
    component: EmailPassword
  },
  {
    path: '/:action(bind)/oauth2',
    name: 'OAuth2',
    component: OAuth2
  },
  {
    path: '/',
    redirect: '/login'
  },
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
    }
  })

const app = createApp(App)

app.use(router)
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
