<template>
  <Message
    v-if="notice && dismissedKey !== notice.key"
    severity="warn"
    size="small"
    closable
    @close="dismiss"
  >
    {{ notice.text }}
  </Message>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useTranslation } from 'i18next-vue'
import axios from 'axios'
import dayjs from 'dayjs'
import duration from 'dayjs/plugin/duration'
import Message from 'primevue/message'

dayjs.extend(duration)

const { t, i18next } = useTranslation()
const subscription = ref(null)
const plan = ref(null)
const trial = ref(null)
const dismissedKey = ref(sessionStorage.getItem('expire_notice_dismiss_key'))
const MINUTE = dayjs.duration(1, 'minute').asMilliseconds()
const HOUR = dayjs.duration(1, 'hour').asMilliseconds()
let timer

if (import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true') {
  const scenario = import.meta.env.VITE_DEBUG_PLAN_NOTICE
  if (['trial', 'plan', 'ended'].includes(scenario)) {
    subscription.value = {
      paygate_status: scenario === 'ended' ? 'canceled' : 'active',
      paygate_auto_renew: false,
      cycle_end: new Date(Date.now() + 3 * 86400000).toISOString()
    }
    if (scenario === 'trial') {
      plan.value = { monthly_quota__trial_hours: 1 }
      trial.value = {
        month_trial_started_at: new Date().toISOString(),
        monthly_trial_seconds: 3600,
        trial_used_seconds: 0,
        trial_exhausted: false
      }
    }
  }
}

const notice = computed(() => {
  if (!subscription.value) return null

  // Stripe statuses of a subscription that lapsed after being active.
  if (
    ['past_due', 'unpaid', 'canceled', 'paused'].includes(subscription.value.paygate_status)
    || trial.value?.trial_exhausted
  ) {
    return {
      key: 'ended_notice',
      text: t('ended_notice', {
        subject: t(plan.value?.monthly_quota__trial_hours != null
          ? 'ended_subject_trial'
          : 'ended_subject_plan'),
        interpolation: { escapeValue: false }
      })
    }
  }
  if (!['active', 'trialing'].includes(subscription.value.paygate_status)) return null

  if (trial.value?.monthly_trial_seconds != null) {
    // The trial clock starts once the user or an associated account has a
    // live sandbox (billing enforcer's trial heartbeat); null until then.
    if (trial.value.month_trial_started_at == null) return null
    const left = trial.value.monthly_trial_seconds - trial.value.trial_used_seconds
    return {
      key: 'trial_ends_notice',
      text: t('trial_ends_notice', {
        time: dayjs.duration(left, 'seconds').humanize()
      })
    }
  }

  const end = Date.parse(subscription.value.cycle_end)
  if (
    !subscription.value.paygate_auto_renew
    && end - Date.now() <= dayjs.duration(7, 'days').asMilliseconds()
  ) {
    return {
      key: 'plan_ends_notice',
      text: t('plan_ends_notice', {
        date: new Date(end).toLocaleDateString(i18next.language),
        interpolation: { escapeValue: false }
      })
    }
  }
  return null
})

const dismiss = () => {
  sessionStorage.setItem('expire_notice_dismiss_key', dismissedKey.value = notice.value?.key)
}

async function refresh() {
  const [billing, usage] = await Promise.all([
    axios.get('/billing/api/v1/subscription'),
    axios.get('/billing/api/v1/quota/vps/free-trial-usage')
  ])
  subscription.value = billing.data.subscription
  plan.value = billing.data.plan
  trial.value = usage.data

  let delay = HOUR
  if (
    trial.value?.monthly_trial_seconds != null
    && trial.value.month_trial_started_at == null
  ) {
    // Trial not started yet: check often so the notice appears soon after
    // the first sandbox starts the trial clock.
    delay = MINUTE
  } else if (notice.value?.key === 'trial_ends_notice') {
    const remaining = dayjs.duration(
      trial.value.monthly_trial_seconds - trial.value.trial_used_seconds,
      'seconds'
    ).asMilliseconds()
    if (remaining <= HOUR) {
      delay = MINUTE
    } else {
      delay = Math.min(HOUR, remaining - HOUR)
    }
  }
  clearTimeout(timer)
  timer = setTimeout(refresh, delay)
}

onMounted(() => {
  if (import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true') {
    // Layout preview uses up one trial minute per second.
    timer = setInterval(() => {
      if (!trial.value) return
      const used = trial.value.trial_used_seconds + 60
      trial.value = {
        ...trial.value,
        trial_used_seconds: used,
        trial_exhausted: used >= trial.value.monthly_trial_seconds
      }
    }, 1000)
  } else {
    refresh()
  }
})

onUnmounted(() => {
  clearTimeout(timer)
})
defineExpose({ refresh })
</script>
