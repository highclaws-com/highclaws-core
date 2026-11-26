<template>
  <Dialog v-model:visible="visible" modal :header="$t('configure_agents')" :style="{ width: '48rem', maxWidth: '90vw' }">
    <div
      v-if="loading && !agents.length"
      class="flex"
      style="min-height: 12rem; align-items: center; justify-content: center;"
    >
      <i class="pi pi-spin pi-spinner text-2xl"></i>
    </div>
    <div v-else class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
      <Carousel
        :value="carouselAgents"
        :orientation="isNarrowScreen ? 'vertical' : 'horizontal'"
        :num-visible="carouselNumVisible"
        :num-scroll="1"
        :show-indicators="false"
        :show-navigators="carouselAgents.length > carouselNumVisible"
        vertical-view-port-height="11rem"
      >
        <template #item="slotProps">
          <div v-if="slotProps.data" class="agent-card">
            <div class="agent-avatar-box">
              <Avatar v-bind="avatarProps(slotProps.data.display_name)" shape="circle" size="xlarge" />
              <Badge
                v-if="slotProps.data.id !== 'default'"
                value="&times;"
                severity="danger"
                class="agent-delete-badge"
                v-tooltip.top="$t('delete_agent')"
                @click="removeAgent(slotProps.data)"
              >
                <i class="pi pi-times" />
              </Badge>
            </div>
            <div class="agent-fields">
              <IconField class="w-full">
                <InputText
                  v-model="slotProps.data.display_name"
                  maxlength="64"
                  :placeholder="$t('assistant_name')"
                  :invalid="!isNameValid(slotProps.data)"
                  :disabled="loading"
                  fluid
                />
                <InputIcon
                  v-if="slotProps.data.display_name && !loading"
                  class="pi pi-times"
                  style="cursor: pointer;"
                  @click="slotProps.data.display_name = ''"
                />
              </IconField>
              <Select
                v-model="slotProps.data.model_rid"
                :options="models"
                optionLabel="name"
                optionValue="id"
                :placeholder="$t('select_model')"
                :disabled="loading"
                showClear
                filter
                fluid
                style="width: 100%;"
                @change="resetToDefaultModelId(slotProps.data)"
              >
                <template #value="slotProps">
                  <div
                    v-if="getModelById(slotProps.value)"
                    class="flex items-center"
                  >
                    <img
                      v-if="!modelProviderIcon(getModelById(slotProps.value).provider).startsWith('pi ')"
                      :src="modelProviderIcon(getModelById(slotProps.value).provider)"
                      :alt="getModelById(slotProps.value).provider"
                      class="mr-2 model-provider-icon"
                    />
                    <i
                      v-else
                      :class="[
                        modelProviderIcon(getModelById(slotProps.value).provider),
                        'mr-2',
                        'model-provider-fallback'
                      ]"
                    ></i>
                    <div>{{ getModelById(slotProps.value).name }}</div>
                  </div>
                  <span v-else>
                    {{ slotProps.placeholder }}
                  </span>
                </template>
                <template #option="slotProps">
                  <div
                    class="model-option-row"
                    v-tooltip.top="modelOptionTooltip(slotProps.option)"
                  >
                    <div class="model-option-main">
                      <img
                        v-if="!modelProviderIcon(slotProps.option.provider).startsWith('pi ')"
                        :src="modelProviderIcon(slotProps.option.provider)"
                        :alt="slotProps.option.provider"
                        class="mr-2 model-provider-icon"
                      />
                      <i
                        v-else
                        :class="[
                          modelProviderIcon(slotProps.option.provider),
                          'mr-2',
                          'model-provider-fallback'
                        ]"
                      ></i>
                      <div>{{ slotProps.option.name }}</div>
                      <i v-if="slotProps.option.isFree" class="pi pi-gift model-gift-icon"></i>
                    </div>
                    <div class="model-option-meta">
                      <span class="model-usage-indicator">
                        <i class="pi pi-box"></i>
                        <span>&times; {{ slotProps.option.used_by_total || 0 }}</span>
                      </span>
                    </div>
                  </div>
                </template>
              </Select>
              <Select
                v-if="getModelById(slotProps.data.model_rid)?.isFree === false"
                :modelValue="slotProps.data.model_id"
                @update:modelValue="value => slotProps.data.model_id = value.trim()"
                :options="slotProps.data.availableModelIds"
                editable
                :loading="slotProps.data.availableModelIdsLoading"
                :disabled="loading"
                fluid
                style="width: 100%;"
                @focus="loadAvailableModelIds(slotProps.data)"
              />
            </div>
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
      <Message v-if="models.length === 0 || error" severity="error" size="small" variant="simple" class="w-full">
        <template v-if="error">{{ error }}</template>
        <template v-else>
          {{ $t('no_models_available') }}<a
            href="#"
            class="text-primary-500 hover:underline"
            @click.prevent="router.push({ path: '/connectors', query: { tab: 'Models' } })"
          >{{ $t('go_to_models') }}</a>
        </template>
      </Message>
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
import { useRouter } from 'vue-router'
import axios from 'axios'
import { useTranslation } from 'i18next-vue'
import { names, uniqueNamesGenerator } from 'unique-names-generator'
import { z } from 'zod'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import IconField from 'primevue/iconfield'
import InputIcon from 'primevue/inputicon'
import Select from 'primevue/select'
import Avatar from 'primevue/avatar'
import Badge from 'primevue/badge'
import Carousel from 'primevue/carousel'
import Button from 'primevue/button'
import Message from 'primevue/message'
import Tooltip from 'primevue/tooltip'
import { avatarProps } from './agentAvatar.js'

const vTooltip = Tooltip

const props = defineProps({
  provisionApiPrefix: String,
  connectorsApiPrefix: String,
  namePattern: RegExp,
  modelProviderIcon: Function,
  modelOptionTooltip: Function,
  mockModels: { type: Array, default: () => [] }
})
const emit = defineEmits(['submitted'])
const { t, i18next } = useTranslation()
const router = useRouter()
const visible = ref(false)
const loading = ref(false)
const requestError = ref('')
const provisionId = ref('')
const agents = ref([])
const models = ref([])
let nextClientKey = 0
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const maxAgents = Number(import.meta.env.VITE_MAX_SANDBOX_AGENTS) || 20
const isNarrowScreen = ref(window.matchMedia('(max-width: 640px)').matches)
window.matchMedia('(max-width: 640px)').onchange = (e) => { isNarrowScreen.value = e.matches }
const carouselAgents = computed(() => (
  agents.value.length < maxAgents ? [...agents.value, null] : agents.value
))
const carouselNumVisible = computed(() => (isNarrowScreen.value ? 1 : 2))
const getModelById = (id) => models.value.find(m => m.id === id)
const mockAgents = [
  { id: 'default', display_name: 'Default Assistant', model_rid: 1, model: { model_id: 'openai/gpt-4o' } },
  { id: 'agent-research', display_name: 'Researcher', model_rid: 6, model: { model_id: 'deepseek/deepseek-r1' } }
]

const nameSchema = z.string().trim().min(1).max(64).regex(props.namePattern)
const agentSchema = z.object({
  id: z.string().nullable(),
  display_name: nameSchema,
  model_rid: z.number().int().nullable(),
  model_id: z.string().nullish()
})

const isNameValid = (agent) => nameSchema.safeParse(agent.display_name).success
const nameError = computed(() => (
  agents.value.some(agent => !nameSchema.safeParse(agent.display_name).success)
    ? t('err_name_invalid_format')
    : ''
))
const error = computed(() => requestError.value || nameError.value)
const isValid = computed(() => (
  agents.value[0]?.id === 'default' &&
  agents.value.length <= maxAgents &&
  agents.value.every(agent => agentSchema.safeParse(agent).success)
))

const toDraft = (agent) => ({
  clientKey: agent.id || `new-${++nextClientKey}`,
  id: agent.id,
  display_name: agent.display_name || (agent.id === 'default' ? t('default_agent') : ''),
  model_rid: agent.model_rid,
  model_id: agent.model?.model_id,
  availableModelIds: [],
  availableModelIdsLoading: false
})

const resetToDefaultModelId = (agent) => {
  agent.model_id = getModelById(agent.model_rid)?.model_id
}

const loadAvailableModelIds = async (agent) => {
  if (isLayoutDebug) return
  agent.availableModelIdsLoading = true
  requestError.value = ''
  try {
    const { data } = await axios.get(`${props.connectorsApiPrefix}models/${agent.model_rid}/ids`)
    agent.availableModelIds = data
  } catch (err) {
    console.error('Failed to list model IDs:', err)
    requestError.value = String(err.response?.data?.detail || err.message)
  } finally {
    agent.availableModelIdsLoading = false
  }
}

const errorText = (err, fallback) => {
  const code = err.response?.data?.detail?.code
  if (code && i18next.exists(`error_code_${code}`)) {
    return t(`error_code_${code}`)
  }
  return t(fallback)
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
  requestError.value = ''
  agents.value = []
  models.value = []
  try {
    if (isLayoutDebug) {
      agents.value = mockAgents.map(toDraft)
      models.value = Math.random() > 0.5 ? [...props.mockModels] : []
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
    requestError.value = errorText(err, 'err_fetch_agents')
  } finally {
    loading.value = false
  }
}

const addAgent = () => {
  if (agents.value.length < maxAgents) {
    const displayName = uniqueNamesGenerator({ dictionaries: [names] })
    agents.value.push(toDraft({ id: null, display_name: displayName, model_rid: null }))
  }
}
const removeAgent = (agent) => { agents.value = agents.value.filter(item => item.clientKey !== agent.clientKey) }

const save = async () => {
  if (!isValid.value) return
  loading.value = true
  requestError.value = ''
  try {
    const res = await axios.put(`${props.provisionApiPrefix}sandbox/agents/${provisionId.value}`, {
      agents: agents.value.map(({ id, display_name, model_rid, model_id }) => ({
        id,
        display_name: display_name.trim(),
        model_rid,
        model_id
      }))
    })
    if (!res.data.reload_job_id) throw new Error(t('err_save_agents'))
    visible.value = false
    emit('submitted', res)
  } catch (err) {
    console.error(err)
    requestError.value = t('err_save_agents')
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

/* Carousel items share the row equally; without this, a long model name such as
   "anthropic/claude-3-5-sonnet-20241022" widens its item: 319px/319px -> 551px/319px. */
:deep(.p-carousel-item) {
  min-width: 0;
}

.agent-avatar-box {
  position: relative;
  align-self: center;
  display: flex;
  justify-content: center;
  width: 4rem;
  height: 4rem;
}

.agent-fields {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  min-width: 0;
}

@media (max-width: 640px) {
  .agent-card {
    flex-direction: row;
    align-items: center;
    gap: 1rem;
    padding: 0.75rem 0.75rem 0.25rem;
  }

  .agent-avatar-box {
    flex-shrink: 0;
  }

  .agent-fields {
    flex: 1;
  }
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

.model-provider-icon {
  width: 18px;
  height: 18px;
  object-fit: contain;
}

.model-provider-fallback {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 1.125rem;
  width: 18px;
  height: 18px;
}

.p-dark .model-provider-icon {
  filter: invert(1);
}

.model-usage-indicator {
  align-items: center;
  color: var(--p-text-color-secondary);
  display: inline-flex;
  font-size: 0.8rem;
  gap: 0.25rem;
  white-space: nowrap;
}

.model-option-row {
  align-items: center;
  display: flex;
  width: 100%;
}

.model-option-main {
  align-items: center;
  display: inline-flex;
  gap: 0.375rem;
  min-width: 0;
}

.model-gift-icon {
  color: var(--p-red-500);
}

.model-option-meta {
  align-items: center;
  display: inline-flex;
  gap: 0.625rem;
  margin-left: auto;
  padding-left: 0.75rem;
}
</style>
