<template>
  <Dialog
    v-model:visible="form.visible"
    modal
    :header="$t('create_sandbox')"
    :style="{ width: '28rem', maxWidth: '90vw' }"
  >
    <div class="flex flex-col gap-4 sandbox-form">
      <div class="flex flex-col gap-1">
        <label for="create_sandbox_name">{{ $t('name') }}</label>
        <IconField>
          <InputText
            id="create_sandbox_name"
            v-model="form.name"
            autocomplete="off"
            :invalid="!nameValidation.success"
            :placeholder="$t('enter_sandbox_name')"
            fluid
            autofocus
            @update:modelValue="validateName"
            @keydown.enter.prevent.stop="submit"
          />
          <InputIcon
            v-if="form.name"
            class="pi pi-times clear-name"
            @click="clearName"
          />
        </IconField>
      </div>

      <div class="flex flex-col gap-1">
        <label for="create_sandbox_tier">{{ $t('sandbox_size') }}</label>
        <Select
          id="create_sandbox_tier"
          v-model="form.tier"
          :options="form.tiers"
          optionValue="tier"
          :optionLabel="tier => $t('sandbox_tier_option', tier)"
          :optionDisabled="tier => !wouldBackupFits(tier)"
          class="w-full"
        />
        <Message v-if="backupTooLarge" size="small" severity="error" variant="simple">
          {{ $t('error_code_backup_exceeds_tier_storage') }}
        </Message>
      </div>

      <div class="flex flex-col gap-1">
        <label for="create_sandbox_model">{{ $t('select_initial_model') }}</label>
        <Select
          id="create_sandbox_model"
          v-model="form.selectedInitialModel"
          :options="form.initialAvailableModels"
          :loading="form.initializing"
          :disabled="form.initializing || form.restore.includes('agents')"
          optionLabel="name"
          :placeholder="$t('select_initial_model_note')"
          showClear
          class="w-full"
        >
          <template #value="slotProps">
            <div v-if="slotProps.value" class="flex items-center">
              <template v-if="!modelProviderIcon(slotProps.value.provider).startsWith('pi ')">
                <img
                  :src="modelProviderIcon(slotProps.value.provider)"
                  :alt="slotProps.value.provider"
                  class="mr-2 model-provider-icon"
                />
              </template>
              <i
                v-else
                :class="[modelProviderIcon(slotProps.value.provider), 'mr-2']"
                class="model-provider-fallback"
              />
              <div>{{ slotProps.value.name }}</div>
            </div>
            <span v-else>{{ slotProps.placeholder }}</span>
          </template>
          <template #option="slotProps">
            <div
              class="model-option-row"
              v-tooltip.top="modelOptionTooltip(slotProps.option)"
            >
              <div class="model-option-main">
                <template v-if="!modelProviderIcon(slotProps.option.provider).startsWith('pi ')">
                  <img
                    :src="modelProviderIcon(slotProps.option.provider)"
                    :alt="slotProps.option.provider"
                    class="mr-2 model-provider-icon"
                  />
                </template>
                <i
                  v-else
                  :class="[modelProviderIcon(slotProps.option.provider), 'mr-2']"
                  class="model-provider-fallback"
                />
                <div>{{ slotProps.option.name }}</div>
                <i v-if="slotProps.option.isFree" class="pi pi-gift model-gift-icon" />
              </div>
              <div class="model-option-meta">
                <span class="model-usage-indicator">
                  <i class="pi pi-box" />
                  <span>&times; {{ slotProps.option.used_by_total || 0 }}</span>
                </span>
              </div>
            </div>
          </template>
        </Select>
        <small
          v-if="form.selectedInitialModel?.isFree"
          class="text-surface-400 dark:text-surface-500 text-xs"
        >
          {{ $t('free_model_notice') }}
        </small>
      </div>

      <div v-if="form.initializing || form.orphanBkts.length > 0" class="flex flex-col gap-1">
        <label for="create_sandbox_backup">{{ $t('attach_orphan_bkt') }}</label>
        <Select
          id="create_sandbox_backup"
          v-model="form.orphanBktProvisionId"
          :options="form.orphanBkts"
          :loading="form.initializing"
          :disabled="form.initializing"
          optionLabel="name"
          optionValue="provision_id"
          :placeholder="$t('select_orphan_bkt')"
          class="w-full"
          showClear
        />
      </div>

      <div
        v-if="restorableKinds.length"
        class="flex flex-col gap-1"
        role="group"
        aria-labelledby="create_sandbox_restore_label"
      >
        <label id="create_sandbox_restore_label">
          {{ $t('restore_on_start_label') }}
        </label>
        <small class="text-surface-400 dark:text-surface-500 text-xs">
          {{ $t('restore_on_start_note') }}
        </small>
        <div v-for="kind in restorableKinds" :key="kind" class="ms-3">
          <label class="flex items-center gap-2">
            <Checkbox v-model="form.restore" :value="kind" />
            <small class="leading-6">
              {{ $t(restoreLabelKeys[kind]) }}
              ({{ formatBackupTimeAgo(selectedOrphan.backups[kind]) }})
            </small>
          </label>
        </div>
      </div>

      <div class="flex flex-col gap-1">
        <label for="create_sandbox_timezone">{{ $t('timezone') }}</label>
        <small class="text-surface-400 dark:text-surface-500 text-xs">
          {{ $t('timezone_note') }}
        </small>
        <Select
          id="create_sandbox_timezone"
          v-model="form.timezone"
          :options="supportedTimezones"
          filter
          class="w-full"
        />
      </div>

      <Message v-if="form.error" size="small" severity="error" variant="simple">
        <TranslationComponent :translation="form.error">
          <template #pricing-link>
            <a href="/pricing" class="text-primary-500 hover:underline">
              {{ $t('view_plans') }}
            </a>
          </template>
        </TranslationComponent>
      </Message>
    </div>

    <div class="dialog-actions">
      <Button
        type="button"
        :label="$t('cancel')"
        severity="secondary"
        :disabled="form.loading"
        @click="form.visible = false"
      />
      <Button
        type="button"
        :label="$t('create')"
        :disabled="form.initializing || form.loading || !nameValidation.success
          || backupTooLarge"
        :loading="form.loading"
        @click="submit"
      />
    </div>
  </Dialog>
</template>

<script setup>
import axios from 'axios'
import dayjs from 'dayjs'
import { computed, reactive, watch } from 'vue'
import { TranslationComponent, useTranslation } from 'i18next-vue'
import { countries, uniqueNamesGenerator } from 'unique-names-generator'
import { z } from 'zod'

import Button from 'primevue/button'
import Checkbox from 'primevue/checkbox'
import Dialog from 'primevue/dialog'
import IconField from 'primevue/iconfield'
import InputIcon from 'primevue/inputicon'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Select from 'primevue/select'
import Tooltip from 'primevue/tooltip'
import { useToast } from 'primevue/usetoast'

import highclawsIcon from '../assets/highclaws.svg'
import mimoIcon from '../assets/mimo.svg'
import xaiIcon from '../assets/xai.svg'
import nousIcon from '../assets/nous.svg'
import openaiIcon from '../assets/openai.svg'
import opencodeZenIcon from '../assets/opencode.ico'
import commandcodeIcon from '../assets/commandcode.svg'
import openrouterIcon from '../assets/openrouter.svg'

const props = defineProps({
  provisionApiPrefix: { type: String, required: true },
  connectorsApiPrefix: { type: String, required: true },
  mockModels: { type: Array, default: () => [] },
  layoutDebug: { type: Boolean, default: false }
})
const emit = defineEmits(['submitted'])

const { t, i18next } = useTranslation()
const toast = useToast()
const vTooltip = Tooltip
const supportedTimezones = Intl.supportedValuesOf ? Intl.supportedValuesOf('timeZone') : []

const nameSchema = z.string()
  .min(1, { message: 'err_name_required' })
  .max(20, { message: 'err_name_too_long' })
  .regex(/^[\p{L}\p{N}_-]+$/u, { message: 'err_name_invalid_format' })

const sandboxNameDictionary = countries.filter(name => nameSchema.safeParse(name).success)

const form = reactive({
  visible: false,
  name: '',
  // Sizes a sandbox can be created with, smallest first, from
  // /provision/public/tiers, e.g.
  // { tier, units, vcpus, memory, storage, restore_safety_margin }.
  tiers: [],
  tier: null,
  timezone: null,
  orphanBktProvisionId: null,
  orphanBkts: [],
  restore: [],
  selectedInitialModel: null,
  initialAvailableModels: [],
  error: null,
  initializing: false,
  loading: false
})

const nameValidation = computed(() => nameSchema.safeParse(form.name))
const selectedOrphan = computed(() => form.orphanBkts.find(
  orphan => orphan.provision_id === form.orphanBktProvisionId
))

// A backup restores only if it fits the tier storage plus the safety margin (GiB).
const wouldBackupFits = (tier) => {
  const backupBytes = selectedOrphan.value?.bkup_bytes || 0
  const limitBytes = (tier.storage + tier.restore_safety_margin) * 1024 ** 3
  return backupBytes <= limitBytes
}

const backupTooLarge = computed(() => {
  const selectedTier = form.tiers.find(tier => tier.tier === form.tier)
  return Boolean(selectedTier) && !wouldBackupFits(selectedTier)
})

const restoreLabelKeys = {
  agents: 'ai_model',
  browser: 'browser_logins',
  databases: 'database'
}
const restorableKinds = computed(() => Object.keys(restoreLabelKeys).filter(
  kind => selectedOrphan.value?.backups?.[kind]
))

watch(restorableKinds, kinds => {
  form.restore = [...kinds]
})

const formatBackupTimeAgo = timestamp => {
  const _lang = i18next.language
  return dayjs(timestamp).fromNow()
}

const modelProviderIcon = (provider) => {
  const icons = {
    openrouter: openrouterIcon,
    nous: nousIcon,
    'opencode-zen': opencodeZenIcon,
    'opencode-go': opencodeZenIcon,
    commandcode: commandcodeIcon,
    'openai-codex': openaiIcon,
    'xai-oauth': xaiIcon,
    highclaws: highclawsIcon,
    'mimo-tokenplan': mimoIcon
  }
  return icons[provider] || openaiIcon
}

const modelOptionTooltip = (model) => t('model_option_tooltip', {
  name: model.name,
  free: model.isFree ? t('yes') : t('no'),
  count: model.used_by_total || 0
})

const parseErrorDetail = (error) => {
  const detail = error?.response?.data?.detail || error?.detail
  const code = detail?.code || error?.response?.data?.error_code || error?.error_code
  if (code && i18next.exists(`error_code_${code}`)) {
    return t(`error_code_${code}`)
  }
  return t('err_create_sandbox_failed')
}

const validateName = () => {
  const result = nameValidation.value
  form.error = result.success ? null : t(result.error.issues[0].message)
  return result.success
}

const clearName = () => {
  form.name = ''
  validateName()
}

const fetchAttachableModels = async () => {
  const [userRes, freeRes] = await Promise.all([
    axios.get(`${props.connectorsApiPrefix}models`, {
      params: { limit: 5, sort_field: 'used_by_total', sort_order: 1 }
    }),
    axios.get(`${props.connectorsApiPrefix}free_models`)
  ])
  const userModels = (userRes.data.items || []).map((model) => ({
    ...model,
    isFree: false
  }))
  const freeModels = (freeRes.data.items || []).map((model) => ({
    ...model,
    isFree: true
  }))
  return [...userModels, ...freeModels]
}

const open = async () => {
  form.visible = true
  if (form.initializing || form.loading) return
  Object.assign(form, {
    name: uniqueNamesGenerator({ dictionaries: [sandboxNameDictionary] }),
    tiers: [],
    tier: null,
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || null,
    orphanBktProvisionId: null,
    orphanBkts: [],
    restore: [],
    selectedInitialModel: null,
    initialAvailableModels: [],
    error: null,
    initializing: true,
    loading: false
  })

  if (props.layoutDebug) {
    form.tiers = [
      { tier: 'sandbox_low_tier1', units: 1, vcpus: 2, memory: 5, storage: 8, restore_safety_margin: 1 },
      { tier: 'sandbox_medium_tier', units: 2, vcpus: 4, memory: 10, storage: 16, restore_safety_margin: 1 },
      { tier: 'sandbox_high_tier', units: 3, vcpus: 6, memory: 15, storage: 24, restore_safety_margin: 1 },
      { tier: 'sandbox_xhigh_tier', units: 4, vcpus: 8, memory: 20, storage: 32, restore_safety_margin: 1 },
      { tier: 'sandbox_xxhigh_tier', units: 5, vcpus: 10, memory: 25, storage: 40, restore_safety_margin: 1 }
    ]
    form.tier = form.tiers[0].tier
    form.initialAvailableModels = [...props.mockModels]
    form.orphanBkts = [
      {
        provision_id: 'mock-backups-both',
        name: 'Curaçao',
        backups: { agents: 1791492577039, browser: 1791492565086, databases: 1791492571039 }
      },
      {
        provision_id: 'mock-backups-agents',
        name: 'Lima',
        backups: { agents: 1791406177039, browser: null },
        bkup_bytes: 10 * 1024 ** 3
      },
      {
        provision_id: 'mock-backups-browser',
        name: 'Oslo',
        backups: { agents: null, browser: 1791319765086 }
      },
      {
        provision_id: 'mock-backups-none',
        name: 'Tokyo',
        backups: null
      }
    ]
  } else {
    try {
      form.tiers = (await axios.get('/provision/public/tiers')).data
      form.tier = form.tiers[0].tier
    } catch (error) {
      // Without sizes nothing can be created; let the dialog be opened again.
      form.initializing = false
      form.visible = false
      throw error
    }
    const [backups, models] = await Promise.allSettled([
      axios.get(`${props.provisionApiPrefix}orphan-bkt`, {
        params: { include_claimed: false, limit: 100 }
      }),
      fetchAttachableModels()
    ])
    if (backups.status === 'fulfilled') {
      form.orphanBkts = backups.value.data.items || []
    } else {
      console.error('Failed to fetch orphan backups:', backups.reason)
      toast.add({
        severity: 'error',
        summary: t('error'),
        detail: t('err_fetch_orphan_bkts'),
        life: 5000
      })
    }
    if (models.status === 'fulfilled') {
      form.initialAvailableModels = models.value
    } else {
      console.error('Failed to fetch models:', models.reason)
    }
  }
  form.selectedInitialModel = form.initialAvailableModels[0] ?? null
  form.initializing = false
}

const submit = async () => {
  if (form.initializing || form.loading || !validateName()) return
  form.loading = true
  form.error = null

  const params = new URLSearchParams()
  if (form.timezone) params.append('timezone', form.timezone)
  if (i18next.language) params.append('locale', i18next.language)
  if (form.orphanBktProvisionId) {
    params.append('recover_storage', form.orphanBktProvisionId)
  }
  const query = params.toString() ? `?${params.toString()}` : ''

  try {
    const response = await axios.post(
      `${props.provisionApiPrefix}job/${form.tier}/${form.name}${query}`,
      {
        restore: selectedOrphan.value ? form.restore : [],
        init_agents: [{
          id: 'default',
          display_name: null,
          model_rid: form.selectedInitialModel?.id ?? null
        }]
      }
    )
    form.visible = false
    toast.add({
      severity: 'info',
      summary: t('info'),
      detail: t('patient_wait_sandbox_ready'),
      life: 5000
    })
    emit('submitted', response)
  } catch (error) {
    console.error('Failed to create sandbox:', error)
    form.error = parseErrorDetail(error)
  } finally {
    form.loading = false
  }
}

defineExpose({ open })
</script>

<style scoped>
.sandbox-form {
  margin-bottom: 2.5rem;
  margin-top: 1.5rem;
}

.clear-name {
  cursor: pointer;
}

.dialog-actions {
  display: flex;
  gap: 2rem;
  justify-content: center;
}

.model-provider-icon,
.model-provider-fallback {
  height: 18px;
  width: 18px;
}

.model-provider-icon {
  object-fit: contain;
}

.model-provider-fallback {
  align-items: center;
  display: inline-flex;
  font-size: 1.125rem;
  justify-content: center;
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

.model-option-meta {
  align-items: center;
  display: inline-flex;
  gap: 0.625rem;
  margin-left: auto;
  padding-left: 0.75rem;
}

.model-gift-icon {
  color: var(--p-red-500);
}

.w-full {
  width: 100%;
}

.p-dark .model-provider-icon {
  filter: invert(1);
}
</style>
