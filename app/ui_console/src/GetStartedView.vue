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
        <div v-if="activeStep === null" class="loading-state">
          <ProgressSpinner stroke-width="4" />
          <span>{{ $t('get_started.loading') }}</span>
        </div>
        <Stepper
          v-else
          :value="activeStep"
          :linear="!isLayoutDebug"
          class="setup-stepper"
          @update:value="activateView(Number($event) - 1)"
        >

          <StepItem value="1">
            <Step value="1">
              <span class="step-title">
                {{ $t('get_started.step_plan') }}
                <i v-if="steps[0].data.complete" class="pi pi-check-circle step-complete-icon" />
              </span>
            </Step>
            <StepPanel>
              <div class="step-panel-content">
                <p class="plan-description">{{ $t('get_started.plan_description') }}</p>
                <section class="plan-card">
                  <div class="plan-icon" aria-hidden="true"><i class="pi pi-wallet" /></div>
                  <div class="plan-card-copy">
                    <div class="plan-card-heading">
                      <span class="plan-name">{{ steps[0].data.name }}</span>
                      <Tag
                        :value="steps[0].data.translatedStatus"
                        :severity="steps[0].data.statusSeverity"
                        rounded
                      />
                    </div>
                    <p v-if="steps[0].data.note" class="plan-card-note">
                      {{ steps[0].data.note }}
                    </p>
                  </div>
                  <Button
                    :label="steps[0].data.actionLabel"
                    icon="pi pi-arrow-up-right"
                    icon-pos="right"
                    @click="$event.view.location.href = '/pricing'"
                  />
                </section>
                <div class="step-actions step-actions-end">
                  <Button
                    v-bind="steps[0].nextButtonProps"
                    @click="activateView(1)"
                  />
                </div>
              </div>
            </StepPanel>
          </StepItem>

          <StepItem value="2">
            <Step value="2">
              <span class="step-title">
                {{ $t('get_started.step_sandbox_model') }}
                <i v-if="steps[1].data.complete" class="pi pi-check-circle step-complete-icon" />
              </span>
            </Step>
            <StepPanel>
              <div class="step-panel-content">
                <div class="checklist">

                  <div class="checklist-item">
                    <Checkbox :model-value="steps[1].data.sandboxCount > 0" binary disabled />
                    <span v-if="steps[1].data.sandboxCount > 0">
                      {{ $t('get_started.sandbox_created') }}
                    </span>
                    <Button
                      v-else
                      :label="$t('create_first_sandbox')"
                      icon="pi pi-plus"
                      @click="createSandboxDialog.open()"
                    />
                  </div>

                  <div class="checklist-item">
                    <Checkbox :model-value="steps[1].data.modelBinding !== null" binary disabled />
                    <span v-if="steps[1].data.modelBinding !== null">
                      {{ $t('get_started.model_bound', {
                        model: steps[1].data.modelBinding.binding_names[0],
                        sandbox: steps[1].data.modelBinding.sandbox_name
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
                              v-bind="externalLink"
                            >
                              {{ $t('configure_agents') }}
                            </RouterLink>
                          </template>
                        </TranslationComponent>
                      </span>
                      <span class="checklist-help">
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

                <div
                  v-if="steps[1].data.modelBinding !== null"
                  class="exercise"
                >
                  <div class="exercise-header">
                    <p class="exercise-instruction">
                      {{ $t('get_started.test_model_provider_api') }}
                    </p>
                    <Button
                      :label="$t('get_started.send_greeting')"
                      icon="pi pi-send"
                      :loading="steps[1].data.testRunning"
                      @click="steps[1].data.runModelHealthTest()"
                    />
                  </div>
                  <blockquote v-if="steps[1].data.modelResponse">
                    {{ steps[1].data.modelResponse }}
                  </blockquote>
                  <Message
                    v-if="steps[1].data.modelHealthy === false"
                    severity="error"
                    size="small"
                    icon="pi pi-times-circle"
                    :closable="false"
                    class="exercise-message"
                  >
                    <TranslationComponent :translation="$t('get_started.model_test_failed')">
                      <template #action>
                        <RouterLink
                          class="checklist-action-link"
                          :to="{ name: 'Sandbox' }"
                          v-bind="externalLink"
                        >
                          {{ $t('configure_agents') }}
                        </RouterLink>
                      </template>
                    </TranslationComponent>
                  </Message>
                </div>

                <div class="checklist">
                  <div class="checklist-item">
                    <Checkbox :model-value="steps[1].data.modelHealthy" binary disabled />
                    <span>{{ $t('get_started.model_working') }}</span>
                  </div>
                </div>

                <div class="step-actions">
                  <Button
                    :label="$t('get_started.back')"
                    icon="pi pi-arrow-left"
                    severity="secondary"
                    @click="activateView(0)"
                  />
                  <Button
                    v-bind="steps[1].nextButtonProps"
                    :loading="steps[2].loading"
                    @click="activateView(2)"
                  />
                </div>
              </div>
            </StepPanel>
          </StepItem>

          <StepItem value="3">
            <Step value="3">
              <span class="step-title">
                {{ $t('get_started.step_connector') }}
                <i v-if="steps[2].data.complete" class="pi pi-check-circle step-complete-icon" />
              </span>
            </Step>
            <StepPanel>
              <div class="step-panel-content">
                <div class="checklist">

                  <div class="checklist-item">
                    <Checkbox :model-value="steps[2].data.connectorCount > 0" binary disabled />
                    <span v-if="steps[2].data.connectorCount > 0">
                      {{ $t('get_started.connector_created') }}
                    </span>
                    <RouterLink
                      v-else
                      class="checklist-action-link"
                      :to="{ name: 'Connectors', query: { tab: 'Connectors' } }"
                      v-bind="externalLink"
                    >
                      {{ $t('create_first_connector') }}
                    </RouterLink>
                  </div>

                  <div class="checklist-item">
                    <Checkbox :model-value="steps[2].data.connectorBound" binary disabled />
                    <span v-if="steps[2].data.connectorBound">
                      {{ $t('get_started.connector_bound', {
                        connector: steps[2].data.connectorNames,
                        sandbox: steps[2].data.connectorBinding.sandbox_name
                      }) }}
                    </span>
                    <template v-else>
                      <RouterLink
                        class="checklist-action-link"
                        :to="{ name: 'Sandbox' }"
                        v-bind="externalLink"
                      >
                        {{ $t('connect_to_im') }}
                      </RouterLink>
                      <span class="checklist-help">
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

                <div v-if="steps[2].data.connectorBound" class="exercise">
                  <p class="exercise-instruction">
                    {{ $t('get_started.browser_test_intro') }}
                  </p>
                  <blockquote>{{ $t('get_started.google_prompt') }}</blockquote>
                  <Message
                    severity="info"
                    size="small"
                    icon="pi pi-info-circle"
                    :closable="false"
                    class="exercise-message"
                  >
                    {{ $t('get_started.browser_test_note') }}
                  </Message>
                </div>

                <div class="checklist">
                  <div class="checklist-item">
                    <Checkbox :model-value="steps[2].data.browserTaskComplete" binary disabled />
                    <span class="browser-task-label">
                      {{ $t('get_started.browser_task_complete') }}
                    </span>
                    <Button
                      v-if="steps[2].data.connectorBound"
                      :label="$t('get_started.view_browser')"
                      icon="pi pi-external-link"
                      icon-pos="right"
                      severity="secondary"
                      outlined
                      class="browser-task-action"
                      as="a"
                      :href="`https://${steps[2].data.connectorBinding.host}/web-browser/`"
                      v-bind="externalLink"
                    />
                  </div>
                </div>

                <div class="step-actions">
                  <Button
                    :label="$t('get_started.back')"
                    icon="pi pi-arrow-left"
                    severity="secondary"
                    @click="activateView(1)"
                  />
                  <Button
                    v-bind="steps[2].nextButtonProps"
                    @click="activateView(3)"
                  />
                </div>
              </div>
            </StepPanel>
          </StepItem>

          <StepItem value="4">
            <Step value="4">
              <span class="step-title">
                {{ $t('get_started.step_ready') }}
                <i v-if="requiredStepsComplete"
                  class="pi pi-check-circle step-complete-icon"/>
              </span>
            </Step>
            <StepPanel>
              <div class="step-panel-content">
                <div class="ready-heading-group">
                  <h2>{{ $t('get_started.good_to_go') }}</h2>
                </div>

                <div class="step-actions">
                  <Button
                    :label="$t('get_started.back')"
                    icon="pi pi-arrow-left"
                    severity="secondary"
                    @click="activateView(2)"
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
                    v-if="activeStep === String(steps.length + 1) && tutorialUrl"
                    :label="$t('tutorial:name')"
                    icon="pi pi-book"
                    as="a"
                    :href="tutorialUrl"
                    v-bind="externalLink"
                  />
                </div>
              </div>
            </StepPanel>
          </StepItem>
        </Stepper>
      </template>
    </Card>
    <CreateSandboxDialog
      ref="createSandboxDialog"
      :provision-api-prefix="provisionApiPrefix"
      :connectors-api-prefix="connectorsApiPrefix"
      :layout-debug="isLayoutDebug"
      :mock-models="mockModels"
      @submitted="refreshView(1)"
    />
  </div>
</template>

<script setup>
import axios from 'axios'
import { createParser } from 'eventsource-parser'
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
import CreateSandboxDialog from './components/CreateSandboxDialog.vue'

const { t, i18next } = useTranslation()
const toast = useToast()
const createSandboxDialog = ref()

const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const isGetStartedDebug = import.meta.env.VITE_GET_STARTED_DEBUG === 'true'
const provisionApiPrefix = import.meta.env.VITE_PROVISION_API_PREFIX
const connectorsApiPrefix = import.meta.env.VITE_CONNECTORS_API_PREFIX

class PlanData {
  subscription = null

  async load() {
    const response = await axios.get('/billing/api/v1/subscription', {
      headers: { Accept: 'application/json' }
    })
    return { subscription: response.data }
  }

  get plan() {
    return this.subscription.intended_plan?.price_internal_key
  }

  get status() { return this.subscription.subscription?.paygate_status }

  get complete() { return ['active', 'trialing', 'past_due'].includes(this.status) }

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
    if (['past_due', 'incomplete'].includes(this.status)) return 'warn'
    if (this.complete) return 'success'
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

async function readResponsesText(body) {
  let text = ''
  const parser = createParser({
    onEvent: (event) => {
      let data = null
      try {
        data = JSON.parse(event.data)
      } catch {
        return
      }
      if (event.event === 'response.output_text.delta' && typeof data.delta === 'string') {
        text += data.delta
      } else if (event.event === 'response.output_text.done' && typeof data.text === 'string') {
        text = data.text
      }
    }
  })
  const reader = body.getReader()
  const decoder = new TextDecoder()
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      parser.feed(decoder.decode(value, { stream: true }))
    }
    parser.feed(decoder.decode())
  } finally {
    reader.releaseLock()
  }
  return text
}

class SandboxData {
  sandboxCount = 0
  modelBinding = null

  testRunning = false
  modelHealthy = null
  modelResponse = ''

  async loadProvisions() {
    const response = await axios.get(`${provisionApiPrefix}provisions`, {
      params: { show_deleted: 'false', limit: 1, page: 0 }
    })
    return response.data.total_records
  }

  async loadModelBinding() {
    const response = await axios.get(`${provisionApiPrefix}sandbox/binding/Models`)
    return response.data
  }

  async load() {
    const [sandboxCount, modelBinding] = await Promise.all([
      this.loadProvisions(),
      this.loadModelBinding()
    ])
    return { sandboxCount, modelBinding }
  }

  get hostUrl() {
    return `https://${this.modelBinding.host}`
  }

  get complete() { return this.sandboxCount > 0 && this.modelHealthy === true }

  async runModelHealthTest() {
    if (this.testRunning) return
    this.modelHealthy = null
    this.modelResponse = ''
    this.testRunning = true
    const controller = new AbortController()
    const timeout = setTimeout(() => controller.abort(), 20000)
    const greeting =
      'Respond with one brief, plain-text greeting to the user. ' +
      `Do not call tools. Reply in ${currentLanguage.value}.`
    try {
      const response = await fetch(
        `${this.hostUrl}/openai-endpoint/v1/responses`,
        {
          method: 'POST',
          credentials: 'include',
          signal: controller.signal,
          headers: {
            Accept: 'text/event-stream',
            'Content-Type': 'application/json',
            Authorization: 'Bearer hermes-api-server-key'
          },
          body: JSON.stringify({
            model: 'hermes-agent',
            stream: true,
            store: false,
            input: [{ role: 'user', content: greeting }]
          })
        }
      )
      if (!response.ok || !response.body) {
        throw new Error(`HTTP ${response.status}`)
      }
      const text = await readResponsesText(response.body)
      if (!text.trim()) {
        throw new Error('Empty model response')
      }
      this.modelResponse = text.trim()
      this.modelHealthy = true
    } catch (error) {
      this.modelHealthy = false
      console.error('Model health check failed', error)
    } finally {
      clearTimeout(timeout)
      this.testRunning = false
    }
  }
}

class ConnectorData {
  connectorCount = 0
  connectorBinding = null
  overview = null

  async loadConnectorCount() {
    const response = await axios.get(`${connectorsApiPrefix}connectors`, {
      params: { limit: 1 }
    })
    return response.data.total_records
  }

  async loadConnectorBinding() {
    const response = await axios.get(`${provisionApiPrefix}sandbox/binding/Connectors`)
    return response.data
  }

  async loadOverview(host) {
    const response = await axios.get(`https://${host}/mgr/api/v1/overview`, {
      headers: { Accept: 'application/json' },
      timeout: 15000,
      withCredentials: true
    })
    return { ...response.data, host }
  }

  async load() {
    const [connectorCount, connectorBinding] = await Promise.all([
      this.loadConnectorCount(),
      this.loadConnectorBinding()
    ])
    const host = (connectorBinding ?? steps[1].data.modelBinding)?.host
    const overview = host ? await this.loadOverview(host) : null
    return { connectorCount, connectorBinding, overview }
  }

  get connectorNames() {
    return new Intl.ListFormat(currentLanguage.value).format(
      this.connectorBinding.binding_names
    )
  }

  get connectorBound() {
    return this.connectorBinding !== null
  }

  get browserTaskComplete() {
    const browser = this.overview?.browser
    return browser?.status === 'ok' && browser.tab_count > 0
  }

  get complete() {
    return this.connectorCount > 0 && this.connectorBound && this.browserTaskComplete
  }
}

class StepState {
  loading = false

  constructor(data, { required = true } = {}) {
    this.data = data
    this.required = required
  }

  get nextButtonProps() {
    const incomplete = !this.data.complete
    return {
      label: t(incomplete && !this.required ? 'get_started.skip_for_now' : 'get_started.next'),
      icon: 'pi pi-arrow-right',
      iconPos: 'right',
      disabled: !isLayoutDebug && incomplete && this.required
    }
  }

  async refresh() {
    if (this.loading || isLayoutDebug) return
    this.loading = true
    try {
      const data = await this.data.load()
      Object.assign(this.data, data)
    } finally {
      this.loading = false
    }
  }
}

const steps = reactive([
  new StepState(new PlanData()),
  new StepState(new SandboxData()),
  // Users can chat from the sandbox home page, so messaging setup is optional.
  new StepState(new ConnectorData(), { required: false })
])
const loading = ref(false)
const activeStep = ref(null)
const requiredStepsComplete = computed(() =>
  steps.filter((step) => step.required).every((step) => step.data.complete)
)
const currentLanguage = ref(i18next.language)
const externalLink = { target: '_blank', rel: 'noopener noreferrer' }
const mockModels = [
  { id: 1, name: 'gpt-4o', provider: 'openrouter', isFree: false, used_by_total: 4 },
  { id: 2, name: 'qwen3-235b', provider: 'highclaws', isFree: true, used_by_total: 1 }
]

const tutorialUrl = computed(() => {
  const { overview } = steps[2].data
  if (!overview?.host) return null
  const languages = [currentLanguage.value, ...i18next.languages]
  const worktree = overview.disks.disks?.find((disk) => (
    languages.some(
      (language) => i18next.t('tutorial:name', { lng: language }) === disk.name
    )
  ))
  if (!worktree) return null
  const name = encodeURIComponent(worktree.name)
  const url = new URL(
    `https://${overview.host}/file-browser/${name}/`,
    window.location.origin
  )
  url.searchParams.set('context', 'tutorial')
  url.searchParams.set('lang', currentLanguage.value)
  url.searchParams.set(
    'theme',
    document.documentElement.classList.contains('p-dark') ? 'dark' : 'light'
  )
  return url.toString()
})

const loadMocks = () => {
  const complete = !isGetStartedDebug
  steps[0].data.subscription = {
    intended_plan: { price_internal_key: 'Standard' },
    plan: { price_internal_key: 'Standard', monthly_quota__trial_hours: null },
    subscription: { paygate_status: complete ? 'active' : 'inactive', quantity: 1 }
  }
  steps[1].data.sandboxCount = complete ? 1 : 0
  steps[1].data.modelBinding = complete
    ? {
        binding_names: ['gpt-4o-mini'],
        provision_id: 'sandbox-demo',
        sandbox_name: 'My Sandbox',
        host: window.location.host
      }
    : null
  steps[1].data.modelHealthy = complete ? true : null
  steps[1].data.modelResponse = complete ? t('get_started.mock_model_response') : ''
  steps[2].data.connectorCount = complete ? 1 : 0
  steps[2].data.connectorBinding = complete
    ? {
        binding_names: ['Telegram', 'Discord'],
        sandbox_name: 'Connector Sandbox',
        host: window.location.host
      }
    : null
  steps[2].data.overview = complete
    ? {
        browser: { status: 'ok', tab_count: 1 },
        disks: { disks: [{ name: i18next.t('tutorial:name') }] }
      }
    : null
}

const refreshView = async (index = steps.length) => {
  const finalIndex = steps.length
  const stepIndexes = index === finalIndex ? steps.keys() : [index]
  for (const stepIndex of stepIndexes) {
    try {
      await steps[stepIndex].refresh()
    } catch (error) {
      console.error(`Get started step ${stepIndex + 1} refresh failed`, error)
      toast.add({
        severity: 'error',
        summary: t('error'),
        detail: t('err_refresh_failed'),
        life: 5000
      })
    }
  }
}

const activateView = (index) => {
  activeStep.value = String(index + 1)
  refreshView(index)
}

const refreshAll = async () => {
  if (loading.value) return
  const initialLoad = activeStep.value === null
  loading.value = true
  if (isLayoutDebug) loadMocks()
  try {
    if (initialLoad) {
      await refreshView()
    } else {
      await refreshView(Number(activeStep.value) - 1)
    }
  } finally {
    if (initialLoad) {
      const firstIncompleteStep = steps.findIndex((step) => !step.data.complete)
      activeStep.value = firstIncompleteStep === -1
        ? String(steps.length + 1)
        : String(firstIncompleteStep + 1)
    }
    loading.value = false
  }
}

let refreshTimer
const onLanguageChanged = (language) => { currentLanguage.value = language }
const onVisibilityChanged = () => {
  if (document.visibilityState === 'visible') refreshAll()
}

onMounted(() => {
  i18next.on('languageChanged', onLanguageChanged)
  document.addEventListener('visibilitychange', onVisibilityChanged)
  refreshTimer = window.setInterval(refreshAll, 15000)
  refreshAll()
})

onUnmounted(() => {
  i18next.off('languageChanged', onLanguageChanged)
  document.removeEventListener('visibilitychange', onVisibilityChanged)
  window.clearInterval(refreshTimer)
})

watch(
  () => activeStep.value === String(steps.length + 1) &&
    requiredStepsComplete.value,
  (complete) => {
    if (complete && !isLayoutDebug) {
      localStorage.setItem('highclaws.get-started.complete', 'true')
    }
  }
)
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

.plan-description {
  color: var(--p-text-color-secondary);
  line-height: 1.6;
  margin: 0;
}

.plan-card {
  align-items: center;
  background: var(--p-content-background);
  border: 1px solid var(--p-content-border-color);
  border-radius: var(--p-border-radius);
  display: grid;
  gap: 1rem;
  grid-template-columns: auto minmax(0, 1fr) auto;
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

.browser-task-label {
  flex: 1 1 auto;
  min-width: 0;
}

.browser-task-action {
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

.checklist-help {
  color: var(--p-text-color-secondary);
}

.step-actions {
  align-items: center;
  display: flex;
  gap: 0.75rem;
  justify-content: space-between;
  padding-top: 0.5rem;
}

.step-actions-end {
  justify-content: flex-end;
}

.exercise {
  background: var(--p-content-background);
  border: 1px solid var(--p-content-border-color);
  border-radius: var(--p-border-radius);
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
  line-height: 1.65;
  margin: 0;
  min-width: 0;
}

.exercise-header .exercise-instruction {
  flex: 1 1 24rem;
}

.exercise blockquote {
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

.ready-heading-group {
  box-sizing: border-box;
  padding: 5rem;
  text-align: center;
  width: 100%;
}

.ready-heading-group h2 {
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

  .plan-card {
    align-items: flex-start;
    grid-template-columns: auto minmax(0, 1fr);
  }

  .plan-card > .p-button {
    grid-column: 1 / -1;
    width: 100%;
  }
}

@media (max-width: 480px) {
  .ready-heading-group {
    padding-inline: 1rem;
  }

  .step-actions {
    align-items: stretch;
    flex-direction: column;
  }

  .step-actions :deep(.p-button) {
    justify-content: center;
    width: 100%;
  }
}
</style>
