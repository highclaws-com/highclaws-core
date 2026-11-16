<template>
  <Dialog
    v-model:visible="visible"
    modal
    :header="$t('connect_computer')"
    :style="{ width: '38rem', maxWidth: '90vw' }"
    @hide="close"
  >
    <div class="flex flex-col gap-4 dialog-body">
      <Message size="small" icon="pi pi-info-circle">
        {{ $t('reverse_ssh_notice') }}
      </Message>
      <span>{{ $t('reverse_ssh_description') }}</span>

      <div v-for="tunnel in tunnels" :key="tunnel.name" class="flex items-center gap-2">
        <i class="pi pi-circle-fill" :class="{ connected: tunnel.connected }"></i>
        <span class="tunnel-name" :title="tunnel.name">{{ tunnel.name }}</span>
        <InputText
          :value="tunnel.code"
          readonly
          class="tunnel-code"
          v-tooltip.top="$t('copy')"
          @click="copy(tunnel)"
        />
        <ButtonGroup>
          <Button
            icon="pi pi-refresh"
            severity="secondary"
            v-tooltip.top="$t('rotate_key')"
            @click="rotate(tunnel)"
          />
          <Button
            icon="pi pi-trash"
            severity="danger"
            v-tooltip.top="$t('reverse_ssh_remove_device')"
            @click="remove(tunnel)"
          />
        </ButtonGroup>
      </div>

      <div class="flex flex-col gap-2">
        <div class="flex gap-2">
          <InputText
            id="tunnel_name"
            v-model="newName"
            placeholder="my-laptop"
            :invalid="!!nameError"
            class="tunnel-name-input"
            @keydown.enter="add"
          />
          <Button
            icon="pi pi-plus"
            :label="$t('reverse_ssh_add_device')"
            :disabled="!newName || !!nameError"
            @click="add"
          />
        </div>
        <Message v-if="nameError" size="small" severity="error" variant="simple">
          {{ $t(nameError) }}
        </Message>
      </div>
    </div>
  </Dialog>
</template>

<script setup>
/* Safe Connect: one tunnel per device, listed by GET /mgr/api/v1/ssh/clients.
   A tunnel's access code is the provisioned endpoint plus its SSH key. */
import { computed, onUnmounted, ref } from 'vue'
import axios from 'axios'
import { useTranslation } from 'i18next-vue'
import { useToast } from 'primevue/usetoast'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Button from 'primevue/button'
import ButtonGroup from 'primevue/buttongroup'
import Message from 'primevue/message'
import Tooltip from 'primevue/tooltip'

const vTooltip = Tooltip
const props = defineProps({ copy: Function })
const { t } = useTranslation()
const toast = useToast()
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'

const visible = ref(false)
const tunnels = ref([])
const newName = ref('')
// The sandbox manager accepts a-z, 0-9 and "-", at most 32 characters.
const nameError = computed(() => {
  const name = newName.value
  if (!name) return ''
  if (!/^[a-z0-9][a-z0-9-]{0,31}$/.test(name)) return 'err_reverse_ssh_tunnel_name'
  if (tunnels.value.some(x => x.name === name)) return 'err_reverse_ssh_device_exists'
  return ''
})
let hostUrl = ''
let endpoint = null
let timer = null

const request = async (method, path = '', data) => {
  if (isLayoutDebug) {
    return {
      clients: [
        { name: 'laptop', connected: true },
        { name: 'tunnel-3f9c', connected: false }
      ],
      key: { key: 'foo', host_key: 'foo' }
    }
  }
  const url = `${hostUrl}/mgr/api/v1/ssh/clients${path}`
  const res = await axios({ method, url, data, timeout: 15000, withCredentials: true })
  return res.data
}

// Wraps fn so a failure shows the manager's message, e.g. "No free client port."
const withErrorToast = (fn) => async (...args) => {
  try {
    await fn(...args)
  } catch (err) {
    const detail = err?.response?.data?.detail
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: typeof detail === 'string' ? detail : t('error'),
      life: 5000
    })
  }
}

const toCode = (key) => btoa(JSON.stringify({ ...endpoint, ...key }))
  // Standard base64 to unpadded base64url.
  .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')

// POST returns the existing key for a known name.
const fetchCode = async (name) => toCode((await request('post', '', { name })).key)

const poll = withErrorToast(async () => {
  const { clients } = await request('get')
  tunnels.value = await Promise.all(clients.map(async ({ name, connected }) => {
    const known = tunnels.value.find(x => x.name === name)
    return { name, connected, code: known?.code || await fetchCode(name) }
  }))
})

const add = withErrorToast(async () => {
  const name = newName.value
  if (!name || nameError.value) return
  tunnels.value.push({ name, connected: false, code: await fetchCode(name) })
  newName.value = ''
})

const rotate = withErrorToast(async (tunnel) => {
  const { key } = await request('post', `/${encodeURIComponent(tunnel.name)}/key`)
  tunnel.code = toCode(key)
  toast.add({
    severity: 'success',
    summary: t('success'),
    detail: t('file_access_secret_rotated_successfully'),
    life: 3000
  })
})

const remove = withErrorToast(async (tunnel) => {
  await request('delete', `/${encodeURIComponent(tunnel.name)}`)
  tunnels.value = tunnels.value.filter(x => x !== tunnel)
})

const copy = (tunnel) => props.copy(tunnel.code, 'address_copied_successfully')

const open = (node) => {
  hostUrl = node.data.hostUrl
  endpoint = node.data.mapped_ports.reverse_ssh
  tunnels.value = []
  newName.value = ''
  visible.value = true
  poll()
  clearInterval(timer)
  timer = setInterval(poll, 5000)
}

const close = () => clearInterval(timer)
onUnmounted(close)

defineExpose({ open })
</script>

<style scoped>
.dialog-body {
  margin: 0.5rem 0 1rem;
}

.pi-circle-fill {
  color: var(--p-surface-400);
}

.pi-circle-fill.connected {
  color: var(--p-green-500);
}

:deep(.tunnel-name-input) {
  flex: 1;
  min-width: 0;
}

.tunnel-name {
  flex: 0 0 9rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

:deep(.tunnel-code) {
  flex: 1;
  min-width: 0;
  cursor: copy;
  background: var(--p-form-field-disabled-background);
  color: var(--p-form-field-disabled-color);
}
</style>
