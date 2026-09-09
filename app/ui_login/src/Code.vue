<template>
  <div class="code-page">
    <Message severity="warn" size="small" icon="pi pi-exclamation-triangle">
      {{ $t('code_do_not_share') }}
    </Message>

    <ProgressSpinner v-if="loading" class="spinner" stroke-width="5" />

    <template v-else-if="token">
      <InputText
        :model-value="token"
        class="token"
        readonly
        :aria-label="$t('code')"
      />
      <Button
        :label="copied ? $t('code_copied') : $t('copy_code')"
        :icon="copied ? 'pi pi-check' : 'pi pi-copy'"
        class="copy-button"
        @click="copyToken"
      />
    </template>

    <Message v-else severity="error" :closable="false">
      {{ $t('errors.code_load_failed') }}
    </Message>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import axios from 'axios'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import ProgressSpinner from 'primevue/progressspinner'

const emit = defineEmits(['claw-focus', 'claw-blur'])
const authBase = (import.meta.env.VITE_AUTH_BASE_URL || '/auth').replace(/\/$/, '')
const layoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const token = ref('')
const loading = ref(true)
const copied = ref(false)

onMounted(async () => {
  emit('claw-focus', 'password')

  if (layoutDebug) {
    token.value = 'eyJhbGciOiJIUzI1NiJ9.preview-login-code.signature'
    loading.value = false
    return
  }

  try {
    const response = await axios.get(`${authBase}/code`, { timeout: 5000 })
    token.value = response.data?.token || ''
  } catch (error) {
    if (error.response?.status === 401) {
      const next = encodeURIComponent(window.location.pathname)
      window.location.assign(`/u/login?next=${next}`)
    }
  } finally {
    loading.value = false
  }
})

onUnmounted(() => emit('claw-blur'))

const copyToken = async () => {
  await navigator.clipboard.writeText(token.value)
  copied.value = true
}
</script>

<style scoped>
.code-page {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.spinner {
  width: 2.5rem;
  height: 2.5rem;
  align-self: center;
}

.token {
  width: 100%;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 0.75rem;
}

.copy-button {
  width: 100%;
}
</style>
