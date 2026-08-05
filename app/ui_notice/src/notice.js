import { createApp, defineComponent, h, onMounted } from 'vue'
import PrimeVue from 'primevue/config'
import Toast from 'primevue/toast'
import ToastService from 'primevue/toastservice'
import { useToast } from 'primevue/usetoast'
import Nora from '@primeuix/themes/nora'
import { INJECTED_NOTICE } from '../notice.config.js'

const script = document.querySelector('script[data-notice-toast]')
// HTML maps data-notice-key to dataset.noticeKey.
const noticeKey = script?.dataset.noticeKey

if (noticeKey && !localStorage.getItem(noticeKey)) {
  const root = document.createElement('div')
  document.body.append(root)

  const NoticeToast = defineComponent({
    setup() {
      const toast = useToast()

      onMounted(() => toast.add({
        severity: 'warn',
        detail: INJECTED_NOTICE,
        closable: true
      }))

      return () => h(Toast, {
        position: 'top-left',
        onClose: () => localStorage.setItem(noticeKey, 'dismissed')
      })
    }
  })

  createApp(NoticeToast)
    .use(PrimeVue, { theme: { preset: Nora } })
    .use(ToastService)
    .mount(root)
}
