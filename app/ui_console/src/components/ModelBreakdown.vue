<template>
  <div class="model-breakdown">
    <div class="model-summary">
      <div v-if="title || quotaMicrodollars != null || $slots.default" class="panel-heading">
        <div v-if="title || $slots.default" class="model-quota-actions">
          <h3 v-if="title">{{ title }}</h3>
          <slot />
        </div>
        <span v-if="quotaMicrodollars != null" class="usage-percent">{{ fill }}%</span>
      </div>
      <MeterGroup :value="modelQuotaMeters" :max="100"
                  :class="{ 'empty-capped-meter': !modelQuotaMeters.length && disabledByCap }" />
      <div class="plan-note-row">
        <div class="usage-caption">{{ modelQuotaUsageLabel }}</div>
        <Button
          v-if="modelTokenBreakdownItems.length"
          type="button"
          class="details-button"
          :label="$t('details')"
          :icon="modelBreakdownExpanded ? 'pi pi-chevron-up' : 'pi pi-chevron-down'"
          iconPos="right"
          severity="secondary"
          text
          size="small"
          :aria-expanded="modelBreakdownExpanded"
          @click="modelBreakdownExpanded = !modelBreakdownExpanded"
        />
      </div>
    </div>

    <div
      v-for="item in modelBreakdownExpanded ? modelTokenBreakdownItems : []"
      :key="item.model"
      class="model-detail"
    >
      <div class="model-breakdown-heading">
        <span class="model-breakdown-name">{{ item.model }}</span>
        <span class="usage-caption">{{ formatBigCount(item.total, '–') }}</span>
      </div>
      <MeterGroup :value="tokenBreakdownMeters(item)" :max="item.total">
        <template #label="{ value }">
          <div style="display: flex; flex-wrap: wrap; gap: 0.75rem; margin-top: 0.75rem;">
            <div v-for="val in value" :key="val.label" style="display: flex; align-items: center; gap: 0.35rem;">
              <span :style="{ backgroundColor: val.color }" style="width: 0.5rem; height: 0.5rem; border-radius: 50%;"></span>
              <span style="font-size: 0.85rem; color: var(--p-text-color-secondary);">{{ val.label }} ({{ formatBigCount(val.value, '–') }})</span>
            </div>
          </div>
        </template>
      </MeterGroup>
      <div class="model-meta-row">
        <span class="usage-caption" v-tooltip.top="t('model_context_hint')"><i class="pi pi-book" />{{ formatBigCount(item.context, '–') }}</span>
        <span class="usage-caption" v-tooltip.top="t('model_price_hint')">{{ formatPrice(item.pricing) }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useTranslation } from 'i18next-vue'
import Button from 'primevue/button'
import MeterGroup from 'primevue/metergroup'
import Tooltip from 'primevue/tooltip'
import { formatBigCount } from './format.js'

const props = defineProps({
  usedTokens: { type: Object, default: () => ({}) },
  pricing: { type: Object, default: () => ({}) },
  contexts: { type: Object, default: () => ({}) },
  usedMicrodollars: { type: Number, default: 0 },
  quotaMicrodollars: Number,
  sandboxCap: Boolean,
  title: String
})
const { t } = useTranslation()
const vTooltip = Tooltip
const modelBreakdownExpanded = ref(false)
const disabledByCap = computed(() => props.sandboxCap && props.quotaMicrodollars != null && props.usedMicrodollars >= props.quotaMicrodollars)
const fill = computed(() => {
  if (props.quotaMicrodollars == null || disabledByCap.value) return 100
  if (props.quotaMicrodollars === 0) return 0
  return Math.min(100, Math.round(100 * props.usedMicrodollars / props.quotaMicrodollars))
})
// Model quota in dollars, e.g. 3928000 / 10000000 microdollars
// -> "$3.93 of $10.00 used"
const dollars = new Intl.NumberFormat(undefined, {
  style: 'currency', currency: 'USD', currencyDisplay: 'narrowSymbol'
})
const modelQuotaUsageLabel = computed(() => {
  const used = dollars.format(props.usedMicrodollars / 1_000_000)
  if (props.quotaMicrodollars == null) return t('model_usage_amount', { used })
  return t('model_quota_used', { used, total: dollars.format(props.quotaMicrodollars / 1_000_000) })
})
const modelQuotaMeters = computed(() => {
  const colors = [
    'var(--p-blue-500)',
    'var(--p-teal-500)',
    'var(--p-orange-500)',
    'var(--p-purple-500)',
    'var(--p-green-500)',
    'var(--p-pink-500)'
  ]

  const models = Object.entries(props.usedTokens)
    .filter(([, usage]) => Number(usage.output_tokens || 0) > 0)
  const totalOutput = models.reduce((sum, [, usage]) => sum + Number(usage.output_tokens), 0)
  return models.map(([model, usage], index) => ({
    label: model,
    color: colors[index % colors.length],
    value: fill.value * Number(usage.output_tokens) / totalOutput
  }))
})

const lookupModelContext = (model) => {
  if (!model) return null
  const [provider, ...rest] = model.split('/')
  const bucket = props.contexts[provider] || {}
  const modelId = rest.join('/').split(':')[0].split('/').pop().toLowerCase()
  if (modelId in bucket) return bucket[modelId]
  // Best effort: longest stored ID that is a prefix of the query, same
  // provider only (e.g. "gemini-3.8-flash-high" -> "gemini-3.8-flash").
  // Returns null when nothing matches; the UI renders that as unknown.
  const hit = Object.keys(bucket).sort((a, b) => b.length - a.length).find((k) => modelId.startsWith(k))
  return hit ? bucket[hit] : null
}

const modelTokenBreakdownItems = computed(() => {
  return Object.entries(props.usedTokens)
    .map(([model, usage]) => {
      const input = usage.input_tokens || 0
      const output = usage.output_tokens || 0
      const cacheRead = usage.cache_read_tokens || 0
      const cacheWrite = usage.cache_write_tokens || 0
      const total = input + output + cacheRead + cacheWrite
      const context = lookupModelContext(model)
      const pricing = props.pricing[model] || props.pricing['_'] || null
      return { model, input, output, cacheRead, cacheWrite, total, context, pricing }
    })
    .filter((entry) => entry.total > 0)
    .sort((a, b) => b.total - a.total)
})


const formatPrice = (pricing) => {
  if (!pricing) return ''
  const parts = [`$${pricing.input_price} in`, `$${pricing.output_price} out`]
  if (pricing.cache_read_price != null) parts.push(`$${pricing.cache_read_price} cache`)
  if (pricing.cache_write_price != null) parts.push(`$${pricing.cache_write_price} write`)
  return parts.join(' · ') + ' /1M'
}

const tokenBreakdownMeters = (item) => [
  { label: t('input_tokens'), color: 'var(--p-blue-500)', value: item.input },
  { label: t('output_tokens'), color: 'var(--p-orange-500)', value: item.output },
  { label: t('cache_read_tokens'), color: 'var(--p-teal-500)', value: item.cacheRead },
  { label: t('cache_write_tokens'), color: 'var(--p-purple-500)', value: item.cacheWrite },
].filter((m) => m.value > 0)

</script>

<style scoped>
.empty-capped-meter :deep(.p-metergroup-meters) {
  background: var(--p-surface-400);
}
.model-breakdown {
  container-type: inline-size;
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 1rem;
  min-width: 0;
}
.model-summary, .model-detail {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  min-width: 0;
  overflow-wrap: anywhere;
  padding: 1rem;
  border: 1px solid var(--p-surface-200);
  border-radius: var(--p-border-radius);
  background: var(--p-surface-0);
}
:global(.p-dark .model-breakdown > .model-summary),
:global(.p-dark .model-breakdown > .model-detail) {
  border-color: var(--p-surface-700);
  background: var(--p-surface-900);
}
.model-summary {
  grid-column: 1 / -1;
  gap: 0.875rem;
}
.model-detail {
  grid-column: span 2;
}
@container (max-width: 900px) {
  .model-detail { grid-column: span 3; }
}
@container (max-width: 640px) {
  .model-detail { grid-column: 1 / -1; }
}
.panel-heading h3 {
  margin: 0;
  font-size: 1rem;
  color: var(--p-text-color);
}
.details-button {
  margin-inline-start: auto;
}
.panel-heading, .plan-note-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem;
  justify-content: space-between;
}
.usage-caption { font-size: 0.875rem; color: var(--p-text-color-secondary); }
.usage-percent { font-weight: 700; color: var(--p-primary-color); margin-inline-start: auto; }
.model-quota-actions {
  align-items: center;
  display: flex;
  gap: 0.5rem;
}

.model-breakdown-heading {
  align-items: center;
  display: flex;
  gap: 0.5rem;
  justify-content: space-between;
}

.model-breakdown-name {
  color: var(--p-text-color);
  font-size: 0.875rem;
  font-weight: 600;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-meta-row {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem 1rem;
  margin-top: 1rem;
}

.model-meta-row .usage-caption {
  align-items: center;
  display: inline-flex;
}

.model-meta-row .pi {
  margin-right: 0.3rem;
}

</style>
