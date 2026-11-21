<template>
  <Dialog
    v-model:visible="visible"
    modal
    :header="$t('sandbox_usage_title')"
    :style="{ width: '32rem', maxWidth: '90vw' }"
  >
    <div v-if="sandbox" class="flex flex-col gap-4">
      <ModelBreakdown
        v-if="usage"
        sandbox-cap
        :quota-microdollars="sandbox.model_cap_dollars == null ? undefined : sandbox.model_cap_dollars * 1_000_000"
        :used-tokens="usage.used_quota__model_tokens"
        :used-microdollars="usage.used_microdollars"
        :pricing="usage.pricing"
        :contexts="contexts"
      >
        <Button
          type="button"
          icon="pi pi-refresh"
          severity="secondary"
          text
          rounded
          size="small"
          :loading="loading"
          v-tooltip.top="$t('refresh')"
          @click="load"
        />
      </ModelBreakdown>
      <label for="model-cap">{{ $t('custom_sandbox_quota') }} (USD)</label>
      <InputGroup>
        <InputNumber
          inputId="model-cap"
          :placeholder="$t('no_limit')"
          v-model="cap"
          mode="currency"
          currency="USD"
          currencyDisplay="narrowSymbol"
          :maxFractionDigits="0"
          :min="0"
          :disabled="loading"
          @keyup.enter="set_cap"
        />
        <Button :label="$t('set')" :loading="loading" @click="set_cap" />
      </InputGroup>
      <Message v-if="error" size="small" severity="error" variant="simple">
        {{ error }}
      </Message>
    </div>
  </Dialog>
</template>

<script setup>
/* Sandbox Usage: current-period model usage of one sandbox, and its cap.
   Usage loads when the dialog opens; the cap is saved to the sandbox. */
import { ref } from 'vue'
import axios from 'axios'
import { useTranslation } from 'i18next-vue'
import { useToast } from 'primevue/usetoast'
import Dialog from 'primevue/dialog'
import Button from 'primevue/button'
import InputGroup from 'primevue/inputgroup'
import InputNumber from 'primevue/inputnumber'
import Message from 'primevue/message'
import Tooltip from 'primevue/tooltip'
import ModelBreakdown from './ModelBreakdown.vue'

const vTooltip = Tooltip
const { t } = useTranslation()
const toast = useToast()
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const billingApiPrefix = import.meta.env.VITE_BILLING_API_PREFIX
const provisionApiPrefix = import.meta.env.VITE_PROVISION_API_PREFIX

const visible = ref(false)
const sandbox = ref(null)
const usage = ref(null)
const contexts = ref({})
// The input being edited; the bar follows the saved sandbox.model_cap_dollars.
const cap = ref(null)
const loading = ref(false)
const error = ref('')

const mockUsage = {
  used_microdollars: 3928000,
  used_quota__model_tokens: { 'openrouter/gpt-4o': { input_tokens: 2909005, output_tokens: 40227 } },
  pricing: {}
}

const load = async () => {
  error.value = ''
  if (isLayoutDebug) {
    usage.value = mockUsage
    return
  }
  // Context sizes are optional; their failure must not hide the usage.
  if (!Object.keys(contexts.value).length) {
    axios.get('/connectors/public/model-context')
      .then(({ data }) => { contexts.value = data })
      .catch(e => console.error('Failed to load model contexts', e))
  }
  loading.value = true
  try {
    const { data } = await axios.get(`${billingApiPrefix}usage/sandbox/${sandbox.value.provision_id}`)
    usage.value = data
  } catch (e) {
    console.error('Failed to load sandbox model usage', e)
    error.value = t('err_load_usage_failed')
  } finally {
    loading.value = false
  }
}

const open = (src) => {
  sandbox.value = src
  usage.value = null
  cap.value = sandbox.value.model_cap_dollars ?? null
  visible.value = true
  load()
}

const set_cap = async () => {
  if (loading.value) return
  error.value = ''
  loading.value = true
  try {
    await axios.post(`${provisionApiPrefix}sandbox/model-cap/${sandbox.value.provision_id}`, {
      model_cap_dollars: cap.value
    })
    sandbox.value.model_cap_dollars = cap.value
    toast.add({
      severity: 'success',
      summary: t('success'),
      detail: t('success_sandbox_cap_updated'),
      life: 3000
    })
  } catch (e) {
    console.error('Failed to set sandbox model cap', e)
    error.value = t('error')
  } finally {
    loading.value = false
  }
}

defineExpose({ open })
</script>
