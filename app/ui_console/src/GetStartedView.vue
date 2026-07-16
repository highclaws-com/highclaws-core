<template>
  <div class="get-started-view">
    <Toast />
    <Card class="get-started-card">
      <template #title>
        <div class="page-heading">
          <div>
            <h1>{{ $t('get_started.title') }}</h1>
          </div>
          <div class="heading-actions">
            <Button
              :label="$t('refresh')"
              icon="pi pi-refresh"
              severity="secondary"
              outlined
              size="small"
              :loading="loading"
              @click="refreshAll"
            />
          </div>
        </div>
      </template>

      <template #subtitle>
        {{ $t('get_started.intro') }}
      </template>

      <template #content>
        <div v-if="loading" class="loading-state">
          <ProgressSpinner stroke-width="4" />
          <span>{{ $t('get_started.loading') }}</span>
        </div>

        <Stepper
          v-else
          v-model:value="activeStep"
          :linear="!isGetStartedDebug"
          class="setup-stepper"
        >
          <StepItem value="1">
            <Step value="1">
              <span class="step-title">
                {{ $t('get_started.step_plan') }}
                <i v-if="stepOne.complete" class="pi pi-check-circle step-complete-icon" />
              </span>
            </Step>
            <StepPanel v-slot="{ activateCallback }">
              <div class="step-panel-content">
                <p class="step-description">{{ $t('get_started.plan_description') }}</p>
                <section class="onboarding-plan-card">
                  <div class="plan-icon" aria-hidden="true"><i class="pi pi-wallet" /></div>
                  <div class="plan-card-copy">
                    <div class="plan-card-heading">
                      <span class="plan-name">{{ stepOne.name }}</span>
                      <Tag
                        :value="stepOne.translatedStatus"
                        :severity="stepOne.statusSeverity"
                        rounded
                      />
                    </div>
                    <p v-if="stepOne.note" class="plan-card-note">{{ stepOne.note }}</p>
                  </div>
                  <Button
                    :label="stepOne.actionLabel"
                    icon="pi pi-arrow-up-right"
                    icon-pos="right"
                    @click="openPricing"
                  />
                </section>
                <Message v-if="stepOne.loadError" severity="warn" :closable="false">
                  {{ $t('get_started.subscription_unknown') }}
                </Message>
                <div class="panel-actions panel-actions-end">
                  <Button
                    :label="$t('get_started.next')"
                    icon="pi pi-arrow-right"
                    icon-pos="right"
                    :disabled="!isGetStartedDebug && !stepOne.complete"
                    @click="activateCallback('2')"
                  />
                </div>
              </div>
            </StepPanel>
          </StepItem>

          <StepItem value="2">
            <Step value="2">
              <span class="step-title">
                {{ $t('get_started.step_sandbox_model') }}
                <i v-if="stepTwo.complete" class="pi pi-check-circle step-complete-icon" />
              </span>
            </Step>
            <StepPanel v-slot="{ activateCallback }">
              <div class="step-panel-content">
                <div class="checklist">
                  <div class="checklist-item">
                    <Checkbox :model-value="stepTwo.sandboxExists" binary disabled />
                    <span v-if="stepTwo.sandboxExists">
                      {{ $t('get_started.sandbox_created') }}
                    </span>
                    <RouterLink
                      v-else
                      class="checklist-action-link"
                      :to="{ name: 'Sandbox' }"
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {{ $t('create_first_sandbox') }}
                    </RouterLink>
                  </div>
                  <div class="checklist-item">
                    <Checkbox :model-value="stepTwo.modelBound" binary disabled />
                    <span v-if="stepTwo.modelBound">
                      {{ $t('get_started.model_bound', {
                        model: stepTwo.boundModelName,
                        sandbox: stepTwo.selectedSandbox.name
                      }) }}
                    </span>
                    <template v-else>
                      <span>
                        <TranslationComponent
                          :translation="$t('get_started.wait_for_sandbox_action', {
                            status: $t('status_ready')
                          })"
                        >
                          <template #action>
                            <RouterLink
                              class="checklist-action-link"
                              :to="{ name: 'Sandbox' }"
                              target="_blank"
                              rel="noopener noreferrer"
                            >
                              {{ $t('set_ai_model') }}
                            </RouterLink>
                          </template>
                        </TranslationComponent>
                      </span>
                      <span class="action-help">
                        <TranslationComponent
                          :translation="$t('get_started.sandbox_menu_hint')"
                        >
                          <template #menu>
                            <span class="simulated-target-action-menu" aria-hidden="true">
                              <i class="pi pi-ellipsis-v" />
                            </span>
                          </template>
                        </TranslationComponent>
                      </span>
                    </template>
                  </div>
                </div>

                <div v-if="stepTwo.modelBound && stepTwo.sandboxReady" class="exercise-box">
                  <div class="exercise-header">
                    <p class="exercise-instruction">
                      {{ $t('get_started.test_model_provider_api') }}
                    </p>
                    <Button
                      :label="$t('get_started.send_greeting')"
                      icon="pi pi-send"
                      :loading="stepTwo.testRunning"
                      @click="runModelHealthTest"
                    />
                  </div>
                  <blockquote>
                    {{ stepTwo.modelResponse || $t('get_started.no_model_response') }}
                  </blockquote>
                  <Message
                    v-if="stepTwo.modelTestFailed"
                    severity="error"
                    size="small"
                    icon="pi pi-times-circle"
                    :closable="false"
                    class="exercise-message"
                  >
                    {{ $t('get_started.model_test_failed') }}
                  </Message>
                </div>

                <div class="checklist">
                  <div class="checklist-item">
                    <Checkbox :model-value="stepTwo.modelWorking" binary disabled />
                    <span v-if="stepTwo.modelWorking">
                      {{ $t('get_started.model_working') }}
                    </span>
                    <span
                      v-else-if="stepTwo.selectedSandbox && !stepTwo.sandboxReady"
                      class="action-help"
                    >
                      {{ $t('get_started.wait_sandbox_ready') }}
                    </span>
                    <span v-else>{{ $t('get_started.model_working') }}</span>
                  </div>
                </div>

                <div class="panel-actions">
                  <Button
                    :label="$t('get_started.back')"
                    icon="pi pi-arrow-left"
                    severity="secondary"
                    @click="activateCallback('1')"
                  />
                  <Button
                    :label="$t('get_started.next')"
                    icon="pi pi-arrow-right"
                    icon-pos="right"
                    :disabled="!isGetStartedDebug && !stepTwo.complete"
                    :loading="stepThree.loading"
                    @click="activateStepThree(activateCallback)"
                  />
                </div>
              </div>
            </StepPanel>
          </StepItem>

          <StepItem value="3">
            <Step value="3">
              <span class="step-title">
                {{ $t('get_started.step_connector') }}
                <i v-if="stepThree.complete" class="pi pi-check-circle step-complete-icon" />
              </span>
            </Step>
            <StepPanel v-slot="{ activateCallback }">
              <div class="step-panel-content">
                <div class="checklist">
                  <div class="checklist-item">
                    <Checkbox :model-value="stepThree.connectorExists" binary disabled />
                    <span v-if="stepThree.connectorExists">
                      {{ $t('get_started.connector_created') }}
                    </span>
                    <RouterLink
                      v-else
                      class="checklist-action-link"
                      :to="{ name: 'Connectors', query: { tab: 'connectors' } }"
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {{ $t('create_first_connector') }}
                    </RouterLink>
                  </div>
                  <div class="checklist-item">
                    <Checkbox :model-value="stepThree.connectorBound" binary disabled />
                    <span v-if="stepThree.connectorBound">
                      {{ $t('get_started.connector_bound') }}
                    </span>
                    <template v-else>
                      <RouterLink
                        class="checklist-action-link"
                        :to="{ name: 'Sandbox' }"
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {{ $t('connect_to_im') }}
                      </RouterLink>
                      <span class="action-help">
                        <TranslationComponent
                          :translation="$t('get_started.sandbox_menu_hint')"
                        >
                          <template #menu>
                            <span class="simulated-target-action-menu" aria-hidden="true">
                              <i class="pi pi-ellipsis-v" />
                            </span>
                          </template>
                        </TranslationComponent>
                      </span>
                    </template>
                  </div>
                </div>

                <div v-if="stepThree.connectorBound" class="exercise-box">
                  <p class="exercise-instruction">{{ $t('get_started.exercise_intro') }}</p>
                  <blockquote>{{ $t('get_started.google_prompt') }}</blockquote>
                  <Message
                    severity="info"
                    size="small"
                    icon="pi pi-info-circle"
                    :closable="false"
                    class="exercise-message"
                  >
                    {{ $t('get_started.browser_observation_warning', {
                      viewBrowser: $t('get_started.view_browser')
                    }) }}
                  </Message>
                </div>

                <div class="checklist">
                  <div class="checklist-item">
                    <Checkbox :model-value="stepThree.browserTaskComplete" binary disabled />
                    <span class="checklist-item-label">{{ $t('get_started.first_task') }}</span>
                    <Button
                      v-if="stepThree.connectorBound"
                      :label="$t('get_started.view_browser')"
                      icon="pi pi-external-link"
                      icon-pos="right"
                      severity="secondary"
                      outlined
                      class="checklist-item-action"
                      @click="openExternal(`${stepTwo.selectedSandbox.hostUrl}/web-browser/`)"
                    />
                  </div>
                </div>

                <div class="panel-actions">
                  <Button
                    :label="$t('get_started.back')"
                    icon="pi pi-arrow-left"
                    severity="secondary"
                    @click="activateCallback('2')"
                  />
                  <Button
                    :label="$t('get_started.next')"
                    icon="pi pi-arrow-right"
                    icon-pos="right"
                    :disabled="!isGetStartedDebug && !stepThree.complete"
                    @click="activateCallback('4')"
                  />
                </div>
              </div>
            </StepPanel>
          </StepItem>

          <StepItem value="4">
            <Step value="4">
              <span class="step-title">
                {{ $t('get_started.step_ready') }}
                <i v-if="stepThree.complete" class="pi pi-check-circle step-complete-icon" />
              </span>
            </Step>
            <StepPanel v-slot="{ activateCallback }">
              <div class="step-panel-content ready-panel">
                <div class="ready-heading-group">
                  <h2>{{ $t('get_started.good_to_go') }}</h2>
                </div>

                <div class="panel-actions">
                  <Button
                    :label="$t('get_started.back')"
                    icon="pi pi-arrow-left"
                    severity="secondary"
                    @click="activateCallback('3')"
                  />
                  <Button
                    :label="$t('get_started.go_to_sandbox')"
                    icon="pi pi-server"
                    severity="secondary"
                    outlined
                    :as="RouterLink"
                    :to="{ name: 'Sandbox' }"
                  />
                  <Button
                    v-if="tutorialUrl"
                    :label="$t('tutorial:name')"
                    icon="pi pi-book"
                    @click="openExternal(tutorialUrl)"
                  />
                </div>
              </div>
            </StepPanel>
          </StepItem>
        </Stepper>
      </template>
    </Card>
  </div>
</template>

<script setup>
import axios from 'axios'
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { TranslationComponent, useTranslation } from 'i18next-vue'

import Button from 'primevue/button'
import Card from 'primevue/card'
import Checkbox from 'primevue/checkbox'
import Message from 'primevue/message'
import ProgressSpinner from 'primevue/progressspinner'
import Step from 'primevue/step'
import StepItem from 'primevue/stepitem'
import StepPanel from 'primevue/steppanel'
import Stepper from 'primevue/stepper'
import Tag from 'primevue/tag'
import Toast from 'primevue/toast'
import { useToast } from 'primevue/usetoast'

const { t, i18next } = useTranslation()
const toast = useToast()

const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const isGetStartedDebug = import.meta.env.VITE_GET_STARTED_DEBUG === 'true'
const provisionApiPrefix = import.meta.env.VITE_PROVISION_API_PREFIX
const connectorsApiPrefix = import.meta.env.VITE_CONNECTORS_API_PREFIX

class StepOne {
  subscription = null
  loadError = false

  get plan() {
    return this.subscription?.intended_plan?.price_internal_key ??
      this.subscription?.plan?.price_internal_key
  }

  get status() { return this.subscription?.subscription?.paygate_status }
  get complete() { return ['active', 'trialing'].includes(this.status) }

  get name() {
    return this.plan
      ? t(`plan_name_${this.plan}`, { defaultValue: this.plan })
      : t('no_active_plan')
  }

  get translatedStatus() {
    return this.status
      ? t(`plan_status_${this.status}`, { defaultValue: this.status })
      : t('plan_status_inactive')
  }

  get statusSeverity() {
    if (this.complete) return 'success'
    if (['past_due', 'incomplete'].includes(this.status)) return 'warn'
    return 'secondary'
  }
  get actionLabel() { return t(this.complete ? 'change_plan' : 'subscribe_plan') }
  get note() {
    if (!this.plan) return ''
    const hours = this.subscription.plan?.monthly_quota__trial_hours
    if (hours != null) return t('plan_note_trial', { hours })
    const quantity = this.subscription.subscription.quantity
    return t('plan_note_quantity', { quantity })
  }
}

class StepTwo {
  sandboxes = []
  sandboxCount = 0
  sandboxId = null
  modelBinding = null
  overview = null
  modelHealthy = false
  modelResponse = ''
  modelTestFailed = false
  testRunning = false

  get selectedSandbox() {
    if (this.sandboxId === null) return null
    const sandbox = this.sandboxes.find(
      (item) => String(item.provisionId) === String(this.sandboxId)
    )
    if (!sandbox) throw new Error(`Sandbox ${this.sandboxId} is missing`)
    return sandbox
  }

  get sandboxExists() { return this.sandboxCount > 0 }

  get sandboxReady() {
    return this.selectedSandbox?.status === 'ready' && Boolean(this.selectedSandbox.hostUrl)
  }

  get boundModelName() {
    return this.modelBinding?.binding_name ??
      this.modelBinding?.binding_provider
  }

  get modelBound() { return this.modelBinding !== null }

  get modelWorking() { return this.modelBound && this.modelHealthy }
  get complete() { return this.sandboxExists && this.modelWorking }
}

class StepThree {
  connectors = []
  connectorId = null
  connectorRefs = []
  loaded = false
  loading = false

  get selectedConnector() {
    if (this.connectorId === null) return null
    const connector = this.connectors.find((item) => String(item.id) === String(this.connectorId))
    if (!connector) throw new Error(`Connector ${this.connectorId} is missing`)
    return connector
  }
  get connectorExists() { return this.connectors.length > 0 }
  get connectorBound() {
    if (!this.selectedConnector || !stepTwo.overview) return false
    const provider = this.selectedConnector.provider.toLowerCase()
    return this.connectorRefs.some((id) => String(id) === String(this.connectorId)) &&
      stepTwo.overview.connectors.providers.some((item) => item.toLowerCase() === provider)
  }
  get browserTaskComplete() {
    if (!stepTwo.overview) return false
    return stepTwo.overview.browser.status === 'ok' && stepTwo.overview.browser.tab_count > 0
  }
  get complete() { return this.connectorExists && this.connectorBound && this.browserTaskComplete }
}

const stepOne = reactive(new StepOne())
const stepTwo = reactive(new StepTwo())
const stepThree = reactive(new StepThree())

const loading = ref(true)
const activeStep = ref('1')
const initialized = ref(false)
const disposed = ref(false)
const currentLanguage = ref(i18next.language)
let browserPollTimer = null

const mockOverview = () => ({
  browser: {
    status: 'ok',
    tab_count: 1,
    top_tabs: [{
      id: 'google-demo-tab',
      title: 'Google',
      url: 'https://www.google.com/?gl=us&pws=0'
    }]
  },
  models: { status: 'ready', items: [{ provider: 'openrouter', model_name: 'gpt-4o-mini' }] },
  connectors: { providers: ['Telegram'] },
  disks: {
    status: 'ready',
    disks: [{ name: i18next.t('tutorial:name'), created_at: new Date().toISOString() }]
  }
})

const withPreferredSettings = (rawUrl) => {
  if (!rawUrl) return null
  const url = new URL(rawUrl, window.location.origin)
  const lang = i18next.resolvedLanguage || i18next.language
  if (lang) url.searchParams.set('lang', lang)
  const theme = document.documentElement.classList.contains('p-dark') ? 'dark' : 'light'
  url.searchParams.set('theme', theme)
  return url.toString()
}

const tutorialWorktree = computed(() => {
  currentLanguage.value
  if (!stepTwo.overview) return null
  return stepTwo.overview.disks.disks.find((disk) => (
    i18next.languages.some(
      (language) => i18next.t('tutorial:name', { lng: language }) === disk.name
    )
  ))
})

const tutorialUrl = computed(() => {
  if (!tutorialWorktree.value || !stepTwo.selectedSandbox) return null
  const name = encodeURIComponent(tutorialWorktree.value.name)
  return withPreferredSettings(
    `${stepTwo.selectedSandbox.hostUrl}/file-browser/${name}?context=tutorial`
  )
})

const normalizeHostUrl = (value) => {
  if (!value) return null
  return /^https?:\/\//i.test(value) ? value.replace(/\/$/, '') : `https://${value}`
}

const loadSubscription = async () => {
  try {
    const response = await axios.get('/billing/api/v1/subscription', {
      headers: { Accept: 'application/json' }
    })
    stepOne.subscription = response.data
    stepOne.loadError = false
  } catch (error) {
    stepOne.loadError = true
    throw error
  }
}

const loadProvisions = async () => {
  const response = await axios.get(`${provisionApiPrefix}provisions`, {
    params: { show_deleted: 'false', limit: 1, page: 0 }
  })
  stepTwo.sandboxCount = response.data.total_records
}

const loadModelBinding = async () => {
  const response = await axios.get(`${provisionApiPrefix}sandbox/model-binding`)
  const binding = response.data
  if (!binding) {
    stepTwo.sandboxes = []
    stepTwo.sandboxId = null
    stepTwo.modelBinding = null
    return
  }

  const sandbox = {
    provisionId: binding.provision_id,
    name: binding.sandbox_name,
    hostUrl: normalizeHostUrl(binding.host_url),
    overview: null,
    status: binding.host_url ? 'checking' : 'preparing'
  }
  stepTwo.sandboxes = [sandbox]
  stepTwo.sandboxId = sandbox.provisionId
  stepTwo.modelBinding = binding
}

const loadConnectors = async () => {
  const response = await axios.get(`${connectorsApiPrefix}connectors`, {
    params: { limit: 50, offset: 0, sort_field: 'used_by_total', sort_order: 1 }
  })
  stepThree.connectors = response.data.items
}

const loadMocks = () => {
  stepOne.subscription = {
    intended_plan: { price_internal_key: 'Standard' },
    plan: { price_internal_key: 'Standard', monthly_quota__trial_hours: null },
    subscription: { paygate_status: 'active', quantity: 1 }
  }
  stepTwo.sandboxes = [{
    provisionId: 'sandbox-demo',
    name: 'My Sandbox',
    hostUrl: window.location.origin,
    status: 'ready'
  }]
  stepTwo.sandboxCount = 1
  stepTwo.modelBinding = {
    binding_id: 'model-demo',
    binding_name: 'gpt-4o-mini',
    binding_provider: 'openrouter'
  }
  stepThree.connectors = [{ id: 'connector-demo', name: 'Telegram', provider: 'Telegram' }]
  stepThree.loaded = true
  stepTwo.sandboxId = 'sandbox-demo'
  stepThree.connectorId = 'connector-demo'
  stepThree.connectorRefs = ['connector-demo']
  stepTwo.overview = mockOverview()
  stepTwo.modelHealthy = true
  stepTwo.modelResponse = t('get_started.mock_model_response')
  stepTwo.modelTestFailed = false
}

const loadSandboxOverview = async (sandbox) => {
  if (!sandbox?.hostUrl) return null
  const response = await axios.get(`${sandbox.hostUrl}/mgr/api/v1/overview`, {
    headers: { Accept: 'application/json' },
    timeout: 7000,
    withCredentials: true
  })
  sandbox.overview = response.data
  sandbox.status = response.data.models?.status === 'reloading' ? 'preparing' : 'ready'
  return response.data
}

const chooseBoundConnector = () => {
  const providers = stepTwo.overview?.connectors?.providers ?? []
  const configuredProviders = new Set(
    providers.map((provider) => provider.toLowerCase())
  )
  const fullyBoundConnector = stepThree.connectors.find((connector) => (
    stepThree.connectorRefs.some((id) => String(id) === String(connector.id)) &&
    configuredProviders.has(connector.provider.toLowerCase())
  ))
  const referencedConnector = stepThree.connectors.find((connector) => (
    stepThree.connectorRefs.some((id) => String(id) === String(connector.id))
  ))
  stepThree.connectorId = fullyBoundConnector?.id ??
    referencedConnector?.id ??
    stepThree.connectors[0]?.id ??
    null
}

const loadConnectorRefs = async () => {
  if (!stepTwo.sandboxId) return []
  const response = await axios.get(
    `${provisionApiPrefix}sandbox/reload/${stepTwo.sandboxId}`,
    { params: { table: 'Connectors' } }
  )
  return response.data.rids
}

const refreshOverview = async () => {
  if (isLayoutDebug || isGetStartedDebug) return
  const overview = await loadSandboxOverview(stepTwo.selectedSandbox)
  if (overview) stepTwo.overview = overview
}

const refreshSelectedState = async () => {
  stepTwo.overview = stepTwo.selectedSandbox?.overview ?? null
  stepTwo.modelHealthy = false
  stepTwo.modelResponse = ''
  stepTwo.modelTestFailed = false
  stepTwo.testRunning = false
  if (!stepTwo.selectedSandbox) return
  await refreshOverview()
}

const loadStepThreeState = async () => {
  if (
    isLayoutDebug ||
    isGetStartedDebug ||
    stepThree.loading ||
    stepThree.loaded
  ) return
  stepThree.loading = true
  stepThree.connectors = []
  stepThree.connectorId = null
  stepThree.connectorRefs = []
  try {
    const results = await Promise.allSettled([
      loadConnectors(),
      loadConnectorRefs()
    ])
    if (results[1].status === 'fulfilled') {
      stepThree.connectorRefs = results[1].value
    }
    stepThree.loaded = results.every((result) => result.status === 'fulfilled')
    if (!stepThree.loaded) {
      toast.add({
        severity: 'error',
        summary: t('error'),
        detail: t('err_refresh_failed'),
        life: 5000
      })
    }
    chooseBoundConnector()
  } finally {
    stepThree.loading = false
  }
}

const activateStepThree = async (activateCallback) => {
  if (stepThree.loading) return
  await loadStepThreeState()
  activateCallback('3')
}

const firstIncompleteStep = () => {
  if (!stepOne.complete) return '1'
  if (!stepTwo.complete) return '2'
  if (!stepThree.complete) return '3'
  return '4'
}

const refreshAll = async () => {
  if (isGetStartedDebug) {
    loading.value = false
    initialized.value = true
    return
  }
  if (loading.value && initialized.value) return
  loading.value = true
  try {
    if (isLayoutDebug) {
      loadMocks()
    } else {
      const results = await Promise.allSettled([
        loadSubscription(),
        loadProvisions(),
        loadModelBinding()
      ])
      await refreshSelectedState()
      stepThree.loaded = false
      if (['3', '4'].includes(activeStep.value)) await loadStepThreeState()
      if (results.some((result) => result.status === 'rejected')) {
        throw new Error('Get started refresh failed')
      }
    }
    if (!initialized.value) activeStep.value = firstIncompleteStep()
  } catch (error) {
    console.error('Get started refresh failed', error)
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t('err_refresh_failed'),
      life: 5000
    })
  } finally {
    loading.value = false
    initialized.value = true
    updateBrowserPolling()
  }
}

const getAssistantResponseText = (data) => {
  const directText = String(data?.output_text || '').trim()
  if (directText) return directText
  return (data?.output || [])
    .filter((item) => item?.role === 'assistant')
    .flatMap((item) => item.content || [])
    .filter((part) => part?.type === 'output_text')
    .map((part) => String(part.text || '').trim())
    .filter(Boolean)
    .join('\n')
}

const getModelGreetingPrompt = () => {
  const locale = i18next.resolvedLanguage || i18next.language || 'en-US'
  return 'Respond with one brief, plain-text greeting to the user. Do not call tools. ' +
    `Reply in ${locale}.`
}

const runModelHealthTest = async () => {
  if (isGetStartedDebug) return
  if (stepTwo.testRunning || !stepTwo.modelBound || !stepTwo.sandboxReady) return
  stepTwo.testRunning = true
  stepTwo.modelHealthy = false
  stepTwo.modelResponse = ''
  stepTwo.modelTestFailed = false
  if (isLayoutDebug) {
    stepTwo.modelResponse = t('get_started.mock_model_response')
    stepTwo.modelHealthy = true
    stepTwo.testRunning = false
    return
  }
  let sessionId = null
  try {
    const response = await axios.post(
      `${stepTwo.selectedSandbox.hostUrl}/openai-endpoint/v1/responses`,
      {
        model: 'hermes-agent',
        stream: false,
        store: false,
        input: [{ role: 'user', content: getModelGreetingPrompt() }]
      },
      {
        withCredentials: true,
        timeout: 60000,
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
          Authorization: 'Bearer hermes-api-server-key'
        }
      }
    )
    sessionId = response.headers?.['x-hermes-session-id']
    const assistantText = getAssistantResponseText(response.data)
    if (response.data?.status !== 'completed' || !assistantText) {
      throw new Error('Empty model response')
    }
    stepTwo.modelResponse = assistantText
    stepTwo.modelHealthy = true
  } catch (error) {
    stepTwo.modelTestFailed = true
    console.error('Model health check failed', error)
  } finally {
    stepTwo.testRunning = false
    if (sessionId) {
      const sessionUrl = `${stepTwo.selectedSandbox.hostUrl}/openai-endpoint/api/sessions/` +
        encodeURIComponent(sessionId)
      axios.delete(
        sessionUrl,
        {
          withCredentials: true,
          timeout: 5000,
          headers: { Authorization: 'Bearer hermes-api-server-key' }
        }
      ).catch(() => {})
    }
  }
}

const stopBrowserPolling = () => {
  if (browserPollTimer) clearTimeout(browserPollTimer)
  browserPollTimer = null
}

const scheduleBrowserPoll = () => {
  const shouldStopPolling = isLayoutDebug ||
    isGetStartedDebug ||
    disposed.value ||
    stepThree.browserTaskComplete ||
    activeStep.value !== '3' ||
    !stepThree.connectorBound
  if (shouldStopPolling) {
    stopBrowserPolling()
    return
  }
  browserPollTimer = setTimeout(async () => {
    try {
      await refreshOverview()
    } catch (error) {
      console.error('Browser state refresh failed', error)
    } finally {
      scheduleBrowserPoll()
    }
  }, 4000)
}

const updateBrowserPolling = () => {
  stopBrowserPolling()
  scheduleBrowserPoll()
}

const openPricing = () => { window.location.href = '/pricing' }

const openExternal = (url) => { if (url) window.open(url, '_blank', 'noopener,noreferrer') }

watch(activeStep, updateBrowserPolling)

watch(() => stepThree.browserTaskComplete, (complete) => { if (complete) stopBrowserPolling() })

watch(
  [activeStep, () => stepOne.complete, () => stepTwo.complete, () => stepThree.complete],
  ([step, planComplete, sandboxModelComplete, connectorComplete]) => {
    const reachedReadyStep = step === '4'
    const prerequisitesComplete = planComplete && sandboxModelComplete && connectorComplete
    if (
      reachedReadyStep &&
      prerequisitesComplete &&
      !isLayoutDebug &&
      !isGetStartedDebug
    ) {
      localStorage.setItem('highclaws.get-started.complete', 'true')
    }
  }
)

const onLanguageChanged = (language) => { currentLanguage.value = language }

onMounted(() => {
  i18next.on('languageChanged', onLanguageChanged)
  refreshAll()
})

onUnmounted(() => {
  disposed.value = true
  stopBrowserPolling()
  i18next.off('languageChanged', onLanguageChanged)
})
</script>

<style scoped>
.get-started-view,
.get-started-card {
  width: 100%;
}

:deep(.get-started-card > .p-card-body) {
  padding: clamp(1rem, 2vw, 1.5rem);
}

.page-heading {
  align-items: flex-start;
  display: flex;
  gap: 1rem;
  justify-content: space-between;
}

.page-heading h1 {
  color: var(--p-text-color);
  font-size: clamp(1.45rem, 3vw, 2rem);
  font-weight: 400;
  margin: 0.2rem 0 0;
}

.heading-actions {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  justify-content: flex-end;
}

.loading-state {
  align-items: center;
  color: var(--p-text-color-secondary);
  display: flex;
  flex-direction: column;
  gap: 1rem;
  justify-content: center;
  min-height: 22rem;
}

.loading-state :deep(.p-progressspinner) {
  height: 3rem;
  width: 3rem;
}

.setup-stepper {
  margin-top: 0.5rem;
}

.step-title {
  align-items: center;
  display: inline-flex;
  gap: 0.55rem;
  font-weight: 400;
}

.step-complete-icon {
  color: var(--p-primary-color);
}

.step-panel-content {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  margin-inline: auto;
  max-width: 46rem;
  padding: 0.75rem 0 1.5rem;
  width: 100%;
}

.step-description {
  color: var(--p-text-color-secondary);
  line-height: 1.6;
  margin: 0;
  max-width: 52rem;
}

.onboarding-plan-card {
  align-items: center;
  background: var(--p-content-background);
  border: 1px solid var(--p-content-border-color);
  border-radius: var(--p-border-radius);
  display: grid;
  gap: 1rem;
  grid-template-columns: auto minmax(0, 1fr) auto;
  max-width: 46rem;
  padding: 1rem;
  width: 100%;
}

.plan-icon {
  align-items: center;
  background: var(--p-content-hover-background);
  border-radius: 999px;
  color: var(--p-text-muted-color);
  display: flex;
  height: 2.75rem;
  justify-content: center;
  width: 2.75rem;
}

.plan-card-copy {
  min-width: 0;
}

.plan-card-note {
  color: var(--p-text-color-secondary);
  font-size: 0.875rem;
  margin: 0.3rem 0 0;
}

.plan-card-heading {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem;
}

.plan-card-heading .plan-name {
  color: var(--p-text-color);
  font-size: 1.15rem;
}

.checklist {
  display: flex;
  flex-direction: column;
  gap: 0.625rem;
}

.checklist-item {
  align-items: center;
  display: flex;
  gap: 0.3rem;
  min-width: 0;
  padding: 0.5rem 0;
}

.checklist-item :deep(.p-checkbox) {
  margin-right: 0.575rem;
}

.checklist-item span {
  overflow-wrap: anywhere;
}

.checklist-item-label {
  flex: 1 1 auto;
  min-width: 0;
}

.checklist-item-action {
  flex: 0 0 auto;
}

.checklist-action-link {
  color: var(--p-primary-color);
  overflow-wrap: anywhere;
  text-decoration: none;
}

.checklist-action-link:hover {
  text-decoration-line: underline;
  text-decoration-style: dashed;
}

.simulated-target-action-menu {
  align-items: center;
  background: var(--p-content-background);
  border: 1px solid var(--p-content-border-color);
  color: var(--p-text-color-secondary);
  display: inline-flex;
  flex: 0 0 auto;
  height: 1.4rem;
  justify-content: center;
  vertical-align: middle;
  width: 1.4rem;
}

.action-help {
  color: var(--p-text-color-secondary);
}

.panel-actions {
  align-items: center;
  display: flex;
  gap: 0.75rem;
  justify-content: space-between;
  padding-top: 0.5rem;
}

.panel-actions-end {
  justify-content: flex-end;
}

.exercise-box {
  background: var(--p-content-background);
  border: 1px solid var(--p-content-border-color);
  border-radius: var(--p-border-radius);
  max-width: 46rem;
  padding: 1.5rem;
  width: 100%;
}

.exercise-header {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem 1.5rem;
  justify-content: space-between;
}

.exercise-instruction {
  color: var(--p-text-color);
  flex: 1 1 24rem;
  line-height: 1.65;
  margin: 0;
  min-width: 0;
}

.exercise-box blockquote {
  background: var(--p-content-hover-background);
  border-left: 3px solid var(--p-primary-color);
  border-radius: 0 var(--p-border-radius) var(--p-border-radius) 0;
  color: var(--p-text-color);
  font-size: 1.05rem;
  margin: 1rem 0 0;
  overflow-wrap: anywhere;
  padding: 0.8rem 1rem;
  white-space: pre-wrap;
}

.exercise-message {
  margin-top: 1rem;
}

.ready-panel {
  align-items: flex-start;
}

.ready-panel .panel-actions {
  width: 100%;
}

.ready-heading-group {
  box-sizing: border-box;
  padding: 5rem;
  text-align: center;
  width: 100%;
}

.ready-panel h2 {
  color: var(--p-text-color);
  font-size: clamp(1.4rem, 3vw, 1.9rem);
  font-weight: 400;
  line-height: 1.2;
  margin: 0;
  white-space: pre-line;
}

@media (max-width: 700px) {
  .page-heading {
    align-items: stretch;
    flex-direction: column;
  }

  .heading-actions {
    justify-content: flex-start;
  }

  .onboarding-plan-card {
    align-items: flex-start;
    grid-template-columns: auto minmax(0, 1fr);
  }

  .onboarding-plan-card > .p-button {
    grid-column: 1 / -1;
    width: 100%;
  }
}

@media (max-width: 480px) {
  .ready-heading-group {
    padding-inline: 1rem;
  }

  .panel-actions {
    align-items: stretch;
    flex-direction: column;
  }

  .panel-actions :deep(.p-button) {
    justify-content: center;
    width: 100%;
  }
}
</style>
