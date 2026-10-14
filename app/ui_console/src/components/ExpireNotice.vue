<template>
  <Message v-if="message" severity="warn" class="expire-notice">
    {{ message }}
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
        monthly_trial_seconds: 3600,
        trial_used_seconds: 0,
        trial_exhausted: false
      }
    }
  }
}

const message = computed(() => {
  const sub = subscription.value
  if (!sub) return ''

  // Stripe statuses of a subscription that lapsed after being active.
  if (
    ['past_due', 'unpaid', 'canceled', 'paused'].includes(sub.paygate_status)
    || trial.value?.trial_exhausted
  ) {
    return t('ended_notice', {
      subject: t(plan.value?.monthly_quota__trial_hours != null
        ? 'ended_subject_trial'
        : 'ended_subject_plan'),
      interpolation: { escapeValue: false }
    })
  }
  if (!['active', 'trialing'].includes(sub.paygate_status)) return ''

  if (trial.value?.monthly_trial_seconds != null) {
    // Remaining trial time from the billing server, rounded up to a minute.
    const left = trial.value.monthly_trial_seconds - trial.value.trial_used_seconds
    const seconds = Math.max(0, Math.ceil(left / 60)) * 60
    const remaining = dayjs.duration(seconds % 86400, 'seconds')
    const units = [
      ['day', Math.floor(seconds / 86400)],
      ['hour', remaining.hours()],
      ['minute', remaining.minutes()]
    ]
    const time = units.filter(([, value]) => value > 0)
      .map(([unit, value]) => new Intl.NumberFormat(i18next.language, {
        style: 'unit', unit, unitDisplay: 'long'
      }).format(value))
    return t('trial_ends_notice', {
      time: new Intl.ListFormat(i18next.language, {
        style: 'long', type: 'unit'
      }).format(time)
    })
  }

  const end = Date.parse(sub.cycle_end)
  if (!sub.paygate_auto_renew && end - Date.now() <= 7 * 86400000) {
    return t('plan_ends_notice', {
      date: new Date(end).toLocaleDateString(i18next.language),
      interpolation: { escapeValue: false }
    })
  }
  return ''
})

async function refresh() {
  const [billing, usage] = await Promise.all([
    axios.get('/billing/api/v1/subscription'),
    axios.get('/billing/api/v1/quota/vps/free-trial-usage')
  ])
  subscription.value = billing.data.subscription
  plan.value = billing.data.plan
  trial.value = usage.data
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
    timer = setInterval(refresh, 60000)
    window.addEventListener('focus', refresh)
  }
})

onUnmounted(() => {
  clearInterval(timer)
  window.removeEventListener('focus', refresh)
})
</script>

<style scoped>
.expire-notice {
  width: calc(100% - 2rem);
  max-width: 1168px;
  margin: 1rem auto 0;
}
</style>
