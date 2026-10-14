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
const now = ref(Date.now())
let timer
let previewTimer
let mounted = false

if (import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true') {
  const scenario = import.meta.env.VITE_DEBUG_PLAN_NOTICE
  if (['trial', 'plan', 'ended'].includes(scenario)) {
    subscription.value = {
      paygate_status: scenario === 'ended' ? 'canceled' : 'active',
      paygate_auto_renew: false,
      cycle_end: new Date(now.value + 3 * 86400000).toISOString()
    }
    if (scenario === 'trial') {
      plan.value = { monthly_quota__trial_hours: 1 }
      trial.value = {
        month_trial_started_at: new Date(now.value).toISOString(),
        monthly_trial_seconds: 3600,
        trial_exhausted: false
      }
    }
  }
}

const trialEnd = computed(() => {
  const usage = trial.value
  return usage?.month_trial_started_at
    ? Date.parse(usage.month_trial_started_at) + usage.monthly_trial_seconds * 1000
    : null
})

const planEnded = computed(() => {
  const sub = subscription.value
  return Boolean(sub && (
    ['past_due', 'unpaid', 'canceled', 'paused'].includes(sub.paygate_status)
    || trial.value?.trial_exhausted
    || (trialEnd.value !== null && trialEnd.value <= now.value)
    || (!sub.paygate_auto_renew && Date.parse(sub.cycle_end) <= now.value)
  ))
})

const message = computed(() => {
  if (!subscription.value) return ''
  if (planEnded.value) {
    return t('ended_notice', {
      subject: t(plan.value?.monthly_quota__trial_hours != null
        ? 'ended_subject_trial'
        : 'ended_subject_plan'),
      interpolation: { escapeValue: false }
    })
  }
  if (!['active', 'trialing'].includes(subscription.value.paygate_status)) return ''

  if (trial.value?.monthly_trial_seconds != null) {
    const end = trialEnd.value
      ?? now.value + trial.value.monthly_trial_seconds * 1000
    const seconds = Math.max(0, Math.ceil((end - now.value) / 60000)) * 60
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
    // Space digits from Chinese or Japanese units: `2天3小时` -> `2 天 3 小时`.
    const cjkSpaced = new Intl.ListFormat(i18next.language, {
      style: 'long', type: 'unit'
    }).format(time)
      .replace(/(\d)(?=[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}])/gu, '$1 ')
      .replace(/([\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}])(?=\d)/gu, '$1 ')
    return t('trial_ends_notice', { time: cjkSpaced })
  }

  const sub = subscription.value
  const end = Date.parse(sub.cycle_end)
  if (!sub.paygate_auto_renew && end - now.value <= 7 * 24 * 60 * 60 * 1000) {
    return t('plan_ends_notice', {
      date: new Date(end).toLocaleDateString(i18next.language),
      interpolation: { escapeValue: false }
    })
  }
  return ''
})

async function refresh() {
  clearTimeout(timer)
  try {
    const [billing, usage] = await Promise.all([
      axios.get('/billing/api/v1/subscription'),
      axios.get('/billing/api/v1/quota/vps/free-trial-usage')
    ])
    subscription.value = billing.data.subscription
    plan.value = billing.data.plan
    trial.value = usage.data
    now.value = Date.now()
  } finally {
    if (mounted) timer = setTimeout(refresh, 60000)
  }
}

onMounted(() => {
  if (import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true') {
    // Layout preview advances the mock clock one minute per second.
    previewTimer = setInterval(() => { now.value += 60000 }, 1000)
  } else {
    mounted = true
    refresh()
    window.addEventListener('focus', refresh)
  }
})

onUnmounted(() => {
  mounted = false
  clearTimeout(timer)
  clearInterval(previewTimer)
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
