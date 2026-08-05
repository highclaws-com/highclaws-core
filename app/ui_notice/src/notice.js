import { createApp, defineComponent, h, onMounted } from 'vue'
import PrimeVue from 'primevue/config'
import Toast from 'primevue/toast'
import ToastService from 'primevue/toastservice'
import { useToast } from 'primevue/usetoast'
import i18next from 'i18next'
import LanguageDetector from 'i18next-browser-languagedetector'
import translations from './translate.json'

const STORAGE_KEY = 'notice-dismissed'

// HTML standard maps data-notice-sha to dataset.noticeSha.
const script = document.querySelector('script[data-notice-toast]')
const noticeSha = script?.dataset.noticeSha

if (noticeSha && localStorage.getItem(STORAGE_KEY) !== noticeSha) {
  i18next
    .use(LanguageDetector)
    .init({
      fallbackLng: 'en-US',
      resources: Object.fromEntries(
        Object.entries(translations).map(([locale, translation]) => [locale, { translation }])
      ),
      detection: {
        order: ['querystring', 'cookie', 'localStorage', 'navigator'],
        lookupQuerystring: 'lang',
        caches: ['localStorage', 'cookie'],
        cookieOptions: { path: '/', sameSite: 'strict' }
      },
      interpolation: {
        escapeValue: false
      }
    })
    .then(() => {
      const root = document.createElement('div')
      document.body.append(root)

      const style = document.createElement('style')
      style.textContent = '.injected-notice-toast { z-index: 2147483647 !important; }'
      document.head.append(style)

      const NoticeToast = defineComponent({
        setup() {
          const toast = useToast()

          onMounted(() => toast.add({
            severity: 'warn',
            summary: i18next.t('injected_notice_summary'),
            detail: i18next.t('injected_notice_detail'),
            sticky: true,
            closable: true
          }))

          return () => h(Toast, {
            position: 'top-center',
            pt: { root: { class: 'injected-notice-toast' } },
            onClose: () => localStorage.setItem(STORAGE_KEY, noticeSha)
          })
        }
      })

      createApp(NoticeToast)
        // Reuse the host page's PrimeVue theme; injecting a new one would override its CSS variables.
        .use(PrimeVue, { theme: 'none' })
        .use(ToastService)
        .mount(root)
    })
}
