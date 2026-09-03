<template>
  <Dialog v-model:visible="visible" modal :header="$t('configure_agents')" :style="{ width: '40rem', maxWidth: '90vw' }">
    <div v-if="loading && !agents.length" class="flex justify-center" style="margin: 3rem 0;">
      <i class="pi pi-spin pi-spinner text-2xl"></i>
    </div>
    <div v-else class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
      <Carousel
        :value="carouselAgents"
        :orientation="isNarrowScreen ? 'vertical' : 'horizontal'"
        :num-visible="carouselNumVisible"
        :num-scroll="1"
        :show-navigators="carouselAgents.length > carouselNumVisible"
        :show-indicators="false"
        vertical-view-port-height="11rem"
      >
        <template #item="slotProps">
          <div v-if="slotProps.data" class="agent-card">
            <div v-if="slotProps.data.id !== 'default'" style="position: relative; align-self: center;">
              <Avatar v-bind="avatarProps(slotProps.data.display_name)" shape="circle" size="xlarge" />
              <Badge
                value="&times;"
                severity="danger"
                class="agent-delete-badge"
                v-tooltip.top="$t('delete_agent')"
                @click="removeAgent(slotProps.data)"
              >
                <i class="pi pi-times" />
              </Badge>
            </div>
            <Avatar v-else v-bind="avatarProps(slotProps.data.display_name)" shape="circle" size="xlarge" style="align-self: center;" />
            <InputText
              v-model="slotProps.data.display_name"
              maxlength="64"
              :placeholder="$t('assistant_name')"
              :invalid="!isNameValid(slotProps.data)"
              :disabled="loading"
              class="w-full"
            />
            <Select
              v-model="slotProps.data.model_rid"
              :options="models"
              optionLabel="name"
              optionValue="id"
              :placeholder="$t('select_model')"
              :invalid="!slotProps.data.model_rid"
              :disabled="loading"
              showClear
              filter
              fluid
              style="width: 100%;"
            />
          </div>
          <div v-else class="agent-card agent-card-add">
            <Button
              icon="pi pi-plus"
              severity="secondary"
              rounded
              :aria-label="$t('add_agent')"
              v-tooltip.top="$t('add_agent')"
              :disabled="loading"
              @click="addAgent"
            />
          </div>
        </template>
      </Carousel>
      <div class="flex" style="align-items: center; gap: 1rem; width: 100%;">
        <Message v-if="error" severity="error" size="small" variant="simple">{{ error }}</Message>
      </div>
    </div>
    <template #footer>
      <div class="flex" style="gap: 2rem; justify-content: center; width: 100%;">
        <Button type="button" :label="$t('cancel')" severity="secondary" @click="visible = false" :disabled="loading" />
        <Button type="button" :label="$t('confirm')" @click="save" :loading="loading" :disabled="!isValid" />
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import { computed, ref } from 'vue'
import axios from 'axios'
import { useTranslation } from 'i18next-vue'
import { z } from 'zod'
import { useToast } from 'primevue/usetoast'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Select from 'primevue/select'
import Avatar from 'primevue/avatar'
import Badge from 'primevue/badge'
import SHA256 from 'crypto-js/sha256'
import { createAvatar } from '@dicebear/core'
import * as pixelArt from '@dicebear/pixel-art'
import Carousel from 'primevue/carousel'
import Button from 'primevue/button'
import Message from 'primevue/message'
import Tooltip from 'primevue/tooltip'

const vTooltip = Tooltip

const props = defineProps({
  provisionApiPrefix: String,
  connectorsApiPrefix: String,
  namePattern: RegExp
})
const emit = defineEmits(['updated'])
const { t } = useTranslation()
const toast = useToast()
const visible = ref(false)
const loading = ref(false)
const error = ref('')
const provisionId = ref('')
const agents = ref([])
const models = ref([])
let nextClientKey = 0
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const maxAgents = Number(import.meta.env.VITE_MAX_CREW_AGENTS) || 5
const isNarrowScreen = ref(window.matchMedia('(max-width: 640px)').matches)
window.matchMedia('(max-width: 640px)').onchange = (e) => { isNarrowScreen.value = e.matches }
const carouselAgents = computed(() => (
  agents.value.length < maxAgents ? [...agents.value, null] : agents.value
))
const carouselNumVisible = computed(() => (isNarrowScreen.value ? 1 : 2))
const agentAvatar = (name) => {
  const normalized = name?.trim().toLowerCase()
  if (!normalized) return null
  return createAvatar(pixelArt, { seed: SHA256(normalized).toString() }).toDataUri()
}
const avatarProps = (name) => {
  const url = agentAvatar(name)
  return url ? { image: url } : { icon: 'pi pi-user' }
}
const mockAgents = [
  { id: 'default', display_name: 'Default Assistant', model_rid: 1 },
  { id: 'agent-research', display_name: 'Researcher', model_rid: 2 }
]
const mockAvailableModels = [
  { id: 1, name: 'gpt-4o', provider: 'openrouter' },
  { id: 2, name: 'claude-3-5-sonnet', provider: 'opencode-zen' }
]

const nameSchema = z.string().trim().min(1).max(64).regex(props.namePattern)
const agentSchema = z.object({
  id: z.string().nullable(),
  display_name: nameSchema,
  model_rid: z.number().int()
})

const isNameValid = (agent) => nameSchema.safeParse(agent.display_name).success
const isValid = computed(() => (
  agents.value[0]?.id === 'default' &&
  agents.value.length <= maxAgents &&
  agents.value.every(agent => agentSchema.safeParse(agent).success)
))

const toDraft = (agent) => ({
  clientKey: agent.id || `new-${++nextClientKey}`,
  id: agent.id,
  display_name: agent.display_name || (agent.id === 'default' ? t('default_agent') : ''),
  model_rid: agent.model_rid
})

const errorText = (err, fallback) => {
  const detail = err.response?.data?.detail
  return typeof detail === 'string' ? detail : detail?.message || err.message || t(fallback)
}

const fetchAgents = async () => (
  await axios.get(`${props.provisionApiPrefix}sandbox/agents/${provisionId.value}`)
).data.agents || []

const fetchModels = async () => {
  const fetchUserModels = async () => {
    const items = []
    while (true) {
      const { data } = await axios.get(`${props.connectorsApiPrefix}models`, {
        params: { limit: 50, offset: items.length, sort_field: 'used_by_total', sort_order: 1 }
      })
      items.push(...(data.items || []))
      if (items.length >= data.total_records) return items
    }
  }
  const [userModels, freeRes] = await Promise.all([
    fetchUserModels(),
    axios.get(`${props.connectorsApiPrefix}free_models`)
  ])
  return [
    ...userModels.map(model => ({ ...model, isFree: false })),
    ...(freeRes.data.items || []).map(model => ({ ...model, isFree: true }))
  ]
}

const open = async (id) => {
  provisionId.value = id
  visible.value = true
  loading.value = true
  error.value = ''
  agents.value = []
  models.value = []
  try {
    if (isLayoutDebug) {
      agents.value = mockAgents.map(toDraft)
      models.value = mockAvailableModels
      return
    }
    const [currentAgents, availableModels] = await Promise.all([fetchAgents(), fetchModels()])
    agents.value = currentAgents.map(toDraft)
    const modelsById = new Map(availableModels.map(model => [model.id, model]))
    currentAgents.forEach(agent => {
      if (agent.model_rid && agent.model && !modelsById.has(agent.model_rid)) {
        modelsById.set(agent.model_rid, {
          id: agent.model_rid,
          name: agent.model.model_id,
          provider: agent.model.provider
        })
      }
    })
    models.value = [...modelsById.values()]
  } catch (err) {
    error.value = errorText(err, 'err_fetch_agents')
  } finally {
    loading.value = false
  }
}

const addAgent = () => {
  if (agents.value.length < maxAgents) {
    agents.value.push(toDraft({ id: null, display_name: '', model_rid: null }))
  }
}
const removeAgent = (agent) => { agents.value = agents.value.filter(item => item.clientKey !== agent.clientKey) }

const waitForJob = async (jobId) => {
  while (true) {
    const { data } = await axios.get(`${props.provisionApiPrefix}job/${jobId}`)
    if (data.status === 'finished') return
    if (!['queued', 'started', 'deferred'].includes(data.status)) throw new Error(data.error_message || data.error || t('err_save_agents'))
    await new Promise(resolve => setTimeout(resolve, 1000))
  }
}

const save = async () => {
  if (!isValid.value) return
  loading.value = true
  error.value = ''
  try {
    const { data } = await axios.put(`${props.provisionApiPrefix}sandbox/agents/${provisionId.value}`, {
      agents: agents.value.map(({ id, display_name, model_rid }) => ({
        id,
        display_name: display_name.trim(),
        model_rid
      }))
    })
    if (!data.reload_job_id) throw new Error(t('err_save_agents'))
    await waitForJob(data.reload_job_id)
    agents.value = (await fetchAgents()).map(toDraft)
    emit('updated')
    toast.add({ severity: 'success', summary: t('success'), detail: t('success_save_agents'), life: 3000 })
    visible.value = false
  } catch (err) {
    console.error(err)
    error.value = t('err_save_agents')
  } finally {
    loading.value = false
  }
}

defineExpose({ open })
</script>

<style scoped>
.agent-card {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  padding: 1rem 0.25rem 0.25rem;
  height: 100%;
}

.agent-card-add {
  align-items: center;
  justify-content: center;
}

.agent-delete-badge {
  position: absolute;
  top: 0;
  right: 0;
  transform: translate(50%, -50%);
  cursor: pointer;
}
</style>
