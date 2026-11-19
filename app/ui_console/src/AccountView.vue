<template>
  <div class="account-view">
    <Toast />
    <Card class="account-card">
      <template #content>
        <div class="account-layout">
          <section class="account-hero">
            <div class="identity-block">
              <a
                href="https://gravatar.com/profile/avatars"
                target="_blank"
                rel="noopener noreferrer"
                class="avatar-link"
                :aria-label="$t('change_avatar_tooltip')"
                v-tooltip.top="$t('change_avatar_tooltip')"
              >
                <Avatar
                  :image="account.avatarUrl"
                  shape="circle"
                  size="xlarge"
                  class="account-avatar"
                  :pt="{ image: { loading: 'lazy' } }"
                  @error="onAvatarError"
                />
              </a>
              <div class="identity-copy">
                <div class="identity-email">{{ account.email }}</div>
                <div class="identity-meta">{{ $t('joined_at_label') }} {{ account.joinedAt }}</div>
                <Button :label="$t('log_off')" icon="pi pi-sign-out" severity="secondary" size="small" outlined class="log-off-button" @click="logOff" />
              </div>
            </div>

            <div class="hero-actions">
              <Button
                type="button"
                icon="pi pi-refresh"
                severity="secondary"
                text
                rounded
                class="account-action-button"
                :aria-label="$t('refresh')"
                :loading="isRefreshing"
                v-tooltip.top="$t('refresh')"
                @click="refreshAccount"
              />
              <Button
                type="button"
                icon="pi pi-ellipsis-v"
                severity="secondary"
                text
                rounded
                class="account-action-button"
                :aria-label="$t('more_actions')"
                v-tooltip.top="$t('more_actions')"
                @click="openActionMenu"
              />
            </div>
          </section>

          <ActionMenu ref="actionMenu" :model="actionItems" />

          <Dialog v-model:visible="deleteAccountDialogVisible" :header="$t('delete_account_confirm_title')" :modal="true" :closable="false" style="width: 25rem">
            <div class="m-0 py-3 line-height-3">{{ $t('delete_account_confirm_message') }}</div>
            <template #footer>
              <Button :label="$t('cancel')" icon="pi pi-times" text @click="deleteAccountDialogVisible = false" />
              <Button :label="$t('confirm_delete')" icon="pi pi-check" severity="danger" @click="confirmDeleteAccount" :loading="isDeletingAccount" />
            </template>
          </Dialog>

          <Dialog v-model:visible="redeemDialog.visible" :header="$t('redeem_more')" :modal="true">
            <div class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
              <div class="flex flex-col gap-1">
                <label for="invite_code">{{ $t('invite_code_prompt') }}</label>
                <InputOtp
                  id="invite_code"
                  v-model="redeemDialog.code"
                  :length="8"
                  size="small"
                  autofocus
                  @change="onInviteCodeChange"
                />
              </div>
              <Message
                v-if="redeemDialog.valid"
                size="small"
                severity="success"
                variant="simple"
                icon="pi pi-check-circle"
              >
                {{ $t('invite_code_valid') }}
              </Message>
              <Message
                v-else-if="redeemDialog.errorKey"
                size="small"
                severity="error"
                variant="simple"
                icon="pi pi-exclamation-circle"
              >
                {{ $t(redeemDialog.errorKey) }}
              </Message>
              <Message severity="warn" size="small" icon="pi pi-exclamation-triangle" style="contain: inline-size;">
                {{ $t('redeem_trial_reset_warning', { end: formatJoinedAt(account.usageMonthEnd) }) }}
              </Message>
            </div>
            <div class="flex" style="justify-content: center;">
              <Button
                :label="$t('redeem')"
                :disabled="!redeemDialog.valid || redeemDialog.loading"
                :loading="redeemDialog.loading"
                @click="redeemInviteCode"
              />
            </div>
          </Dialog>

          <Dialog v-model:visible="modelPackageDialog.visible" :header="$t('model_package_buy')" :modal="true" style="width: 25rem">
            <div class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
              <div class="flex flex-col gap-1">
                <label for="model_package_amount">{{ $t('model_package_amount') }}</label>
                <InputNumber
                  inputId="model_package_amount"
                  v-model="modelPackageDialog.amount"
                  mode="currency"
                  currency="USD"
                  currencyDisplay="narrowSymbol"
                  :maxFractionDigits="0"
                  :min="5"
                  :max="1000"
                  autofocus
                />
                <small>{{ $t('model_package_min', { min: 5 }) }}</small>
              </div>
              <div class="flex flex-col gap-1">
                <div class="flex" style="justify-content: space-between;">
                  <span>{{ $t('model_package_you_pay') }}</span>
                  <strong>${{ modelPackageDialog.amount }}</strong>
                </div>
                <div class="flex" style="justify-content: space-between;">
                  <span>{{ $t('model_package_you_get') }}</span>
                  <strong>
                    {{ $t('model_package_credits', {
                      amount: Math.floor(modelPackageDialog.amount * account.modelPackageMultiplier)
                    }) }}
                  </strong>
                </div>
              </div>
              <Message severity="info" size="small" icon="pi pi-info-circle">
                {{ $t('model_package_expire_note') }}
              </Message>
            </div>
            <div class="flex" style="justify-content: center;">
              <Button
                :label="$t('model_package_checkout')"
                :disabled="!modelPackageDialog.amount"
                :loading="modelPackageDialog.loading"
                @click="buyModelPackage"
              />
            </div>
          </Dialog>

          <section class="account-card-grid">
            <div class="summary-tile">
              <span class="summary-label">{{ $t('plan') }}</span>
              <div class="summary-value-row">
                <span class="summary-value">{{ tPlan(account.plan) }}</span>
                <Tag
                  :value="subscriptionTag.label"
                  :severity="subscriptionTag.severity"
                  rounded
                />
              </div>
              <div class="plan-note-row">
                <div class="usage-caption">{{ planNote }}</div>
                <Button
                  :label="planActionLabel"
                  severity="secondary"
                  text
                  size="small"
                  class="plan-action-button"
                  @click="changePlan"
                />
              </div>
            </div>

            <div v-if="account.showCredit" class="summary-tile">
              <span class="summary-label">{{ $t('credit') }}</span>
              <span class="summary-value">{{ account.credit }}</span>
              <div class="usage-caption">{{ $t('credit_caption') }}</div>
            </div>

            <div
              v-if="account.isPaid && account.paygateAutoRenew && likelyActiveStatus.includes(account.subscriptionStatus?.toLowerCase())"
              class="summary-tile"
            >
              <span class="summary-label">
                {{ $t('auto_cancel_title') }}
              </span>
              <div class="flex align-items-start mt-3" style="gap: 12px;">
                <Checkbox
                  v-model="account.checkedAutoCancel"
                  :binary="true"
                  inputId="auto_cancel_cb"
                  @change="toggleAutoCancel"
                  class="mt-1"
                />
                <label
                  for="auto_cancel_cb"
                  class="usage-caption m-0 cursor-pointer select-none text-color"
                >
                  {{ $t('auto_cancel_desc_1')
                  }}<span
                    v-tooltip.top="$t('auto_cancel_tooltip_period', {
                      start: formatJoinedAt(account.usageMonthStart),
                      end: formatJoinedAt(account.usageMonthEnd)
                    })"
                  ><span
                    style="border-bottom: 1px dashed currentColor; padding-bottom: 1px;"
                  >{{ $t('auto_cancel_desc_2') }}</span
                  ><i
                    class="pi pi-question-circle invoice-amount-help"
                    style="margin-left: 6px; margin-right: 2px;"
                  /></span
                  >{{ $t('auto_cancel_desc_3') }}
                </label>
              </div>
              <div class="usage-caption mt-2 flex align-items-center text-color-secondary">
                <span v-if="account.usageLastActivityAt">
                  <i class="pi pi-wave-pulse mr-2"></i>
                  {{ $t('auto_cancel_last_active', { lastActive: formatRelativeTime(account.usageLastActivityAt) }) }}
                </span>
                <span v-else>
                  {{ $t('auto_cancel_no_activity') }}
                </span>
              </div>
            </div>

            <div v-if="account.showTrial" class="usage-panel">
              <div class="panel-heading">
                <div>
                  <h3>{{ $t('free_trial_hours') }}</h3>
                </div>
                <span class="usage-percent">{{ trialPercent }}%</span>
              </div>
              <ProgressBar :value="trialPercent" :showValue="false" class="usage-progress" />
              <div class="plan-note-row">
                <div class="usage-caption">{{ trialUsageLabel }}</div>
                <Button
                  :label="$t('redeem_more')"
                  severity="secondary"
                  text
                  size="small"
                  class="plan-action-button"
                  @click="showRedeemDialog"
                />
              </div>
            </div>

            <div class="usage-panel vps-panel">
              <div class="panel-heading">
                <div>
                  <h3>{{ $t('sandbox_units') }}</h3>
                </div>
                <span class="usage-percent">{{ account.vpsUsed }} / {{ account.vpsQuota }}</span>
              </div>
              <ProgressBar :value="vpsPercent" :showValue="false" class="usage-progress" />
              <div class="usage-caption">{{ $t('vps_usage_caption', { used: account.vpsUsed, total: account.vpsQuota }) }}</div>
            </div>

            <div class="usage-panel">
              <div class="panel-heading">
                <div>
                  <h3>{{ $t('backup_usage') }}</h3>
                </div>
                <span class="usage-percent">{{ backupPercent }}%</span>
              </div>
              <ProgressBar :value="backupPercent" :showValue="false" class="usage-progress" />
              <div class="usage-caption">{{ $t('backup_usage_label') }}</div>
            </div>

            <div class="usage-panel model-quota-panel">
              <div class="panel-heading">
                <div>
                  <h3>{{ $t('model_quota_usage_summary') }}</h3>
                </div>
                <div class="model-quota-actions">
                  <span class="usage-percent">{{ account.modelQuotaPercent }}%</span>
                  <Button
                    v-if="modelTokenBreakdownItems.length"
                    type="button"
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
              <MeterGroup :value="modelQuotaMeters" :max="100" />
              <div class="plan-note-row">
                <div class="usage-caption">{{ modelQuotaUsageLabel }}</div>
                <Button
                  v-if="hasActiveSubscription"
                  :label="$t('model_package_buy')"
                  severity="secondary"
                  text
                  size="small"
                  class="plan-action-button"
                  @click="showModelPackageDialog"
                />
              </div>
            </div>

            <div
              v-for="item in modelBreakdownExpanded ? modelTokenBreakdownItems : []"
              :key="item.model"
              class="summary-tile"
            >
              <div class="model-breakdown-heading">
                <span class="model-breakdown-name">{{ item.model }}</span>
                <span class="usage-caption">{{ formatBigCount(item.total) }}</span>
              </div>
              <MeterGroup :value="tokenBreakdownMeters(item)" :max="item.total">
                <template #label="{ value }">
                  <div style="display: flex; flex-wrap: wrap; gap: 0.75rem; margin-top: 0.75rem;">
                    <div v-for="val in value" :key="val.label" style="display: flex; align-items: center; gap: 0.35rem;">
                      <span :style="{ backgroundColor: val.color }" style="width: 0.5rem; height: 0.5rem; border-radius: 50%;"></span>
                      <span style="font-size: 0.85rem; color: var(--p-text-color-secondary);">{{ val.label }} ({{ formatBigCount(val.value) }})</span>
                    </div>
                  </div>
                </template>
              </MeterGroup>
              <div class="model-meta-row">
                <span class="usage-caption" v-tooltip.top="t('model_context_hint')"><i class="pi pi-book" />{{ formatBigCount(item.context) }}</span>
                <span class="usage-caption" v-tooltip.top="t('model_price_hint')">{{ formatPrice(item.pricing) }}</span>
              </div>
            </div>
          </section>

          <section class="invoice-section">
            <div class="section-heading">
              <div>
                <h3>{{ $t('invoices') }}</h3>
              </div>
            </div>

            <DataTable :value="account.invoices" class="w-full" stripedRows>
              <template #empty>
                <div class="invoice-empty">{{ $t('no_invoices_yet') }}</div>
              </template>
              <Column :header="$t('invoice_date')" style="min-width: 130px">
                <template #body="slotProps">
                  <span>{{ formatInvoiceDate(slotProps.data.created) }}</span>
                </template>
              </Column>
              <Column :header="$t('invoice_period')" style="min-width: 190px">
                <template #body="slotProps">
                  <span>{{ formatInvoicePeriod(slotProps.data) }}</span>
                </template>
              </Column>
              <Column style="min-width: 110px">
                <template #header>
                  <span class="p-column-title invoice-amount-header">
                    <span>{{ $t('invoice_amount') }}</span>
                    <i class="pi pi-question-circle invoice-amount-help" v-tooltip.top="$t('invoice_amount_help')" />
                  </span>
                </template>
                <template #body="slotProps">
                  <span v-tooltip.top="invoiceLineDescription(slotProps.data)">{{ formatInvoiceAmount(slotProps.data) }}</span>
                </template>
              </Column>
              <Column :header="$t('invoice_amount_paid')" style="min-width: 110px">
                <template #body="slotProps">
                  <span>{{ formatInvoicePaidAmount(slotProps.data) }}</span>
                </template>
              </Column>
              <Column field="status" :header="$t('invoice_status')" style="min-width: 110px">
                <template #body="slotProps">
                  <Tag :value="invoiceStatusLabel(slotProps.data.status)" :severity="invoiceSeverity(slotProps.data.status)" rounded />
                </template>
              </Column>
              <Column bodyClass="invoice-action-cell" style="width: 130px; min-width: 130px">
                <template #header>
                  <div class="invoice-action-header">{{ $t('invoice_action_view') }}</div>
                </template>
                <template #body="slotProps">
                  <div class="invoice-actions">
                    <Button
                      v-if="slotProps.data.hosted_invoice_url"
                      as="a"
                      :href="localizedUrl(slotProps.data.hosted_invoice_url)"
                      target="_blank"
                      rel="noopener noreferrer"
                      icon="pi pi-external-link"
                      severity="secondary"
                      text
                      rounded
                    />
                    <Button
                      v-if="slotProps.data.invoice_pdf"
                      as="a"
                      :href="slotProps.data.invoice_pdf"
                      target="_blank"
                      rel="noopener noreferrer"
                      icon="pi pi-file-pdf"
                      severity="secondary"
                      text
                      rounded
                    />
                  </div>
                </template>
              </Column>
            </DataTable>

            <Paginator
              v-if="invoiceTotalRecords > invoiceRows"
              :rows="invoiceRows"
              :first="invoicePage * invoiceRows"
              :totalRecords="invoiceTotalRecords"
              class="invoice-paginator"
              @page="onInvoicePageChange"
            />
          </section>
        </div>
      </template>
    </Card>
  </div>
</template>

<script setup>
import SHA256 from 'crypto-js/sha256'
import { createAvatar } from '@dicebear/core'
import * as pixelArt from '@dicebear/pixel-art'
import dayjs from 'dayjs'
import relativeTime from 'dayjs/plugin/relativeTime'
import localizedFormat from 'dayjs/plugin/localizedFormat'
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { useTranslation } from 'i18next-vue'
import { useRoute, useRouter } from 'vue-router'

import Avatar from 'primevue/avatar'
import Button from 'primevue/button'
import Card from 'primevue/card'
import Checkbox from 'primevue/checkbox'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Dialog from 'primevue/dialog'
import InputNumber from 'primevue/inputnumber'
import InputOtp from 'primevue/inputotp'
import Message from 'primevue/message'
import MeterGroup from 'primevue/metergroup'
import Paginator from 'primevue/paginator'
import ProgressBar from 'primevue/progressbar'
import Tag from 'primevue/tag'
import Tooltip from 'primevue/tooltip'
import Toast from 'primevue/toast'
import { useToast } from 'primevue/usetoast'
import ActionMenu from './components/ActionMenu.vue'

dayjs.extend(relativeTime)
dayjs.extend(localizedFormat)

const actionMenu = ref()
const toast = useToast()
const route = useRoute()
const router = useRouter()
const { t, i18next } = useTranslation()
const vTooltip = Tooltip
const invoiceRows = 5
const invoicePage = ref(0)
const invoiceTotalRecords = ref(0)
const modelBreakdownExpanded = ref(false)

const isRefreshing = ref(false)
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const provisionApiPrefix = import.meta.env.VITE_PROVISION_API_PREFIX
const billingApiPrefix = import.meta.env.VITE_BILLING_API_PREFIX

const mockAccount = {
  email: 'ada@example.com',
  avatarUrl: '',
  joinedAt: 'June 2026',
  plan: 'Free Trial',
  subscriptionStatus: 'active',
  planTrialHours: 4,
  planQuantity: 1,
  credit: '$18.40',
  showCredit: true,
  backupUsed: 42,
  backupTotal: 100,
  modelQuotaPercent: 39,
  modelQuotaUsedMicrodollars: 3928000,
  modelQuotaMicrodollars: 10000000,
  modelPackageMultiplier: 1.2,
  modelQuotaTokens: {
    'openrouter/gpt-4o': { input_tokens: 1240000, output_tokens: 18500, cache_read_tokens: 620000, cache_write_tokens: 31000 },
    'opencode-go/mimo-v2.5-pro': { input_tokens: 1058000, output_tokens: 14381, cache_read_tokens: 410000, cache_write_tokens: 0 },
    'opencode-go/deepseek-v4-pro': { input_tokens: 611005, output_tokens: 7346, cache_read_tokens: 0, cache_write_tokens: 0 },
    'highclaws/gemini-3.8-flash-high': { input_tokens: 320000, output_tokens: 9100, cache_read_tokens: 0, cache_write_tokens: 0 }
  },
  modelContexts: {
    'openrouter': { 'gpt-4o': 128000 },
    'opencode-go': { 'mimo-v2.5-pro': 1048576, 'deepseek-v4-pro': 1000000 },
    'highclaws': { 'gemini-3.8-flash': 1048576 }
  },
  modelPricing: {
    'openrouter/gpt-4o': { input_price: 2.5, output_price: 10 },
    'opencode-go/mimo-v2.5-pro': { input_price: 0.435, output_price: 0.87, cache_read_price: 0.003625 },
    '_': { input_price: 0.14, output_price: 0.28, cache_read_price: 0.0028 }
  },

  trialUsedSeconds: 5.5 * 60 * 60,
  trialTotalSeconds: 24 * 60 * 60,
  trialStartedAt: new Date(Date.now() - 4 * 60 * 60 * 1000).toISOString(),
  trialLoadedAt: Date.now(),
  showTrial: true,
  vpsUsed: 1,
  vpsQuota: 2,

  isPaid: true,
  planRecurring: true,
  checkedAutoCancel: true,
  paygateAutoRenew: false,
  usageMonthStart: new Date(Date.now() - 15 * 24 * 60 * 60 * 1000).toISOString(),
  usageMonthEnd: new Date(Date.now() + 15 * 24 * 60 * 60 * 1000).toISOString(),
  usageLastActivityAt: new Date(Date.now() - 2 * 24 * 60 * 60 * 1000).toISOString(),

  invoices: [
    {
      id: 'in_1TnpXuLYXD799VGIjvFJsnVs',
      amount_paid: 0,
      currency: 'usd',
      status: 'paid',
      created: 1782779342,
      lines: {
        data: [{
          amount: -1198,
          currency: 'usd',
          description: 'Unused time on 2 \u00d7 Sandbox Go after 02 Jul 2026',
          period: { start: 1782964935, end: 1785643270 }
        }]
      },
      hosted_invoice_url: 'https://invoice.stripe.com/i/acct_1TlZnYLYXD799VGI/test_YWNjdF8xVGxabllMWVhENzk5VkdJLF9VblFPSGdjUWJrQ1RQdURISVh3N3Mwb0JUdUM5Y1JSLDE3MzMyMzIzMg0200JBtzvDHt?s=ap',
      invoice_pdf: 'https://pay.stripe.com/invoice/acct_1TlZnYLYXD799VGI/test_YWNjdF8xVGxabllMWVhENzk5VkdJLF9VblFPSGdjUWJrQ1RQdURISVh3N3Mwb0JUdUM5Y1JSLDE3MzMyMzIzMg0200JBtzvDHt/pdf?s=ap'
    },
    {
      id: 'in_1TnXYtLYXD799VGIa33DSG7R',
      amount_paid: 599,
      currency: 'usd',
      status: 'open',
      created: 1782710211,
      lines: {
        data: [{
          amount: 599,
          currency: 'usd',
          description: '1 x Sandbox Go monthly subscription',
          period: { start: 1780118211, end: 1782710211 }
        }]
      },
      hosted_invoice_url: 'https://invoice.stripe.com/i/acct_1TlZnYLYXD799VGI/test_YWNjdF8xVGxabllMWVhENzk5VkdJLF9VbjdvWUFTelc0RmpBM0NISzByQnpVNWVLMVZ4ekpnLDE3MzMyMzIzMg02001470C7U4?s=ap',
      invoice_pdf: 'https://pay.stripe.com/invoice/acct_1TlZnYLYXD799VGI/test_YWNjdF8xVGxabllMWVhENzk5VkdJLF9VbjdvWUFTelc0RmpBM0NISzByQnpVNWVLMVZ4ekpnLDE3MzMyMzIzMg02001470C7U4/pdf?s=ap'
    },
    {
      id: 'in_1TnWvHLYXD799VGIZOWxndEu',
      amount_paid: 6000,
      currency: 'usd',
      status: 'void',
      created: 1782707755,
      lines: {
        data: [{
          amount: 6000,
          currency: 'usd',
          description: 'One-time account credit purchase',
          period: { start: 1782707755, end: 1782707755 }
        }]
      },
      hosted_invoice_url: 'https://invoice.stripe.com/i/acct_1TlZnYLYXD799VGI/test_YWNjdF8xVGxabllMWVhENzk5VkdJLF9Vbjc5MlRSOWpER1cwYzhXUnF6WFk4a0UzOTBnQWp0LDE3MzMyMzIzMg0200bw3DPG44?s=ap',
      invoice_pdf: 'https://pay.stripe.com/invoice/acct_1TlZnYLYXD799VGI/test_YWNjdF8xVGxabllMWVhENzk5VkdJLF9Vbjc5MlRSOWpER1cwYzhXUnF6WFk4a0UzOTBnQWp0LDE3MzMyMzIzMg0200bw3DPG44/pdf?s=ap'
    }
  ]
}

const defaultAccount = {
  email: '',
  avatarUrl: '',
  joinedAt: '-',
  plan: '-',
  subscriptionStatus: null,
  planTrialHours: null,
  planQuantity: 1,
  credit: '',
  showCredit: false,
  backupUsed: 0,
  backupTotal: 0,
  modelQuotaPercent: 0,
  modelQuotaUsedMicrodollars: 0,
  modelQuotaMicrodollars: 0,
  modelPackageMultiplier: 1,
  modelQuotaTokens: {},
  modelContexts: {},
  modelPricing: {},

  trialUsedSeconds: 0,
  trialTotalSeconds: 0,
  trialStartedAt: null,
  trialLoadedAt: null,
  showTrial: false,
  vpsUsed: 0,
  vpsQuota: 0,

  isPaid: false,
  planRecurring: false,
  checkedAutoCancel: true,
  paygateAutoRenew: false,
  usageMonthStart: null,
  usageMonthEnd: null,
  usageLastActivityAt: null,

  invoices: []
}

const account = reactive(isLayoutDebug ? { ...mockAccount } : { ...defaultAccount })
invoiceTotalRecords.value = account.invoices.length

const percent = (used, total) => total > 0 ? Math.min(100, Math.round((used / total) * 100)) : 0
const backupPercent = computed(() => percent(account.backupUsed, account.backupTotal))
const trialPercent = computed(() => percent(account.trialUsedSeconds, account.trialTotalSeconds))
const vpsPercent = computed(() => percent(account.vpsUsed, account.vpsQuota))
// Model quota in dollars, e.g. 3928000 / 10000000 microdollars
// -> "$3.93 of $10.00 used"
const modelQuotaUsageLabel = computed(() => t('model_quota_used', {
  used: formatMoney(account.modelQuotaUsedMicrodollars / 10000),
  total: formatMoney(account.modelQuotaMicrodollars / 10000)
}))
const modelQuotaMeters = computed(() => {
  const colors = [
    'var(--p-blue-500)',
    'var(--p-teal-500)',
    'var(--p-orange-500)',
    'var(--p-purple-500)',
    'var(--p-green-500)',
    'var(--p-pink-500)'
  ]

  const models = Object.entries(account.modelQuotaTokens)
    .filter(([, usage]) => Number(usage.output_tokens || 0) > 0)

  const totalDecode = models.reduce(
    (total, [, usage]) => total + Number(usage.output_tokens || 0),
    0
  )

  return models.map(([model, usage], index) => ({
    label: model,
    color: colors[index % colors.length],
    value: account.modelQuotaPercent * Number(usage.output_tokens || 0) / totalDecode
  }))
})

const lookupModelContext = (model) => {
  if (!model) return null
  const [provider, ...rest] = model.split('/')
  const bucket = account.modelContexts[provider] || {}
  const modelId = rest.join('/').split(':')[0].split('/').pop().toLowerCase()
  if (modelId in bucket) return bucket[modelId]
  // Best effort: longest stored ID that is a prefix of the query, same
  // provider only (e.g. "gemini-3.8-flash-high" -> "gemini-3.8-flash").
  // Returns null when nothing matches; the UI renders that as unknown.
  const hit = Object.keys(bucket).sort((a, b) => b.length - a.length).find((k) => modelId.startsWith(k))
  return hit ? bucket[hit] : null
}

const modelTokenBreakdownItems = computed(() => {
  return Object.entries(account.modelQuotaTokens)
    .map(([model, usage]) => {
      const input = usage.input_tokens || 0
      const output = usage.output_tokens || 0
      const cacheRead = usage.cache_read_tokens || 0
      const cacheWrite = usage.cache_write_tokens || 0
      const total = input + output + cacheRead + cacheWrite
      const context = lookupModelContext(model)
      const pricing = account.modelPricing[model] || account.modelPricing['_'] || null
      return { model, input, output, cacheRead, cacheWrite, total, context, pricing }
    })
    .filter((entry) => entry.total > 0)
    .sort((a, b) => b.total - a.total)
})

const formatBigCount = (value) => {
  const tokens = Number(value || 0)
  if (tokens <= 0) return '–'
  const units = ['', 'K', 'M', 'B', 'T']
  const i = Math.min(Math.floor(Math.log(tokens) / Math.log(1000)), units.length - 1)
  const compact = parseFloat((tokens / Math.pow(1000, i)).toFixed(1))
  return `${compact}${units[i]}`
}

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

const actionItems = computed(() => [
  { label: t('change_email'), icon: 'pi pi-envelope', command: () => gotoURouteWithNext('/change/email') },
  { label: t('bind_account'), icon: 'pi pi-link', command: () => gotoURouteWithNext('/bind/oauth2') },
  { label: t('change_password'), icon: 'pi pi-key', command: () => gotoURouteWithNext('/change/password') },
  { separator: true },
  { label: t('delete_account'), icon: 'pi pi-trash', danger: true, command: showDeleteAccountDialog }
])

const openActionMenu = async (event) => {
  const target = event.currentTarget
  actionMenu.value.hide()
  await nextTick()
  actionMenu.value.show(event, target)
}

const fetchJson = async (url, options = {}) => {
  const { headers, ...rest } = options
  const response = await fetch(url, {
    ...rest,
    headers: { Accept: 'application/json', ...(headers || {}) }
  })
  if (!response.ok) throw new Error(`${url}: ${response.status}`)
  return response.json()
}

// Everything is billed in USD, so show the plain "$" rather than the locale's "US$" or "$US"
const formatMoney = (cents, currency = 'USD') => new Intl.NumberFormat(undefined, {
  style: 'currency',
  currency,
  currencyDisplay: 'narrowSymbol'
}).format(cents / 100)

const formatJoinedAt = (value) => dayjs(value).format('LL')
const formatPreciseDate = (value) => dayjs(value).format('LLL')
const formatRelativeTime = (value) => dayjs(value).fromNow()

const formatHours = (seconds) => {
  const hours = seconds / 3600
  return Number.isInteger(hours) ? String(hours) : hours.toFixed(1)
}

const tPlan = (name) => {
  if (!name || name === '-') return t('no_active_plan');
  return t('plan_name_' + name, { defaultValue: name });
}
const likelyActiveStatus = ['active', 'trialing', 'past_due']
const hasActiveSubscription = computed(() =>
  likelyActiveStatus.includes(account.subscriptionStatus?.toLowerCase())
)
// Plan status tag, e.g.
// active + auto-renew on -> { label: "Active", severity: "success" }
// active recurring plan + auto-renew off -> { label: "Not renewing", severity: "warn" }
// active one-time or free plan -> { label: "Active", severity: "success" }
// canceled or no subscription -> { label: "Canceled" / "Inactive", severity: "secondary" }
const subscriptionTag = computed(() => {
  if (!account.subscriptionStatus) {
    return { label: t('plan_status_inactive'), severity: 'secondary' }
  }
  const label = t(
    'plan_status_' + account.subscriptionStatus.toLowerCase(),
    { defaultValue: account.subscriptionStatus }
  )
  if (!hasActiveSubscription.value) {
    return { label, severity: 'secondary' }
  } else if (account.planRecurring && !account.paygateAutoRenew) {
    return { label: t('plan_status_not_renewing'), severity: 'warn' }
  } else {
    return { label, severity: 'success' }
  }
})
const planActionLabel = computed(() =>
  t(hasActiveSubscription.value ? 'change_plan' : 'subscribe_plan')
)
const planNote = computed(() => {
  if (!account.plan || account.plan === '-') return ''
  if (account.planTrialHours) return t('plan_note_trial', { hours: account.planTrialHours })
  return t('plan_note_quantity', { quantity: account.planQuantity || 1 })
})

const trialUsageLabel = computed(() => {
  if (!account.showTrial) return ''
  if (account.trialStartedAt) {
    return t('trial_started_ago', {
      time: dayjs(account.trialStartedAt).from(account.trialLoadedAt, true),
      total: formatHours(account.trialTotalSeconds)
    })
  }
  return t('trial_not_started', { total: formatHours(account.trialTotalSeconds) })
})

const getAvatarSeed = () => SHA256((account.email || '').trim().toLowerCase()).toString()

const updateAvatar = () => {
  if (!account.email) {
    account.avatarUrl = 'https://www.gravatar.com/avatar/0?default=mp&size=200'
  } else {
    // random=<timestamp> makes every load a new URL, so a cached copy
    // never hides a recent Gravatar change.
    account.avatarUrl = 'https://www.gravatar.com/avatar/' + getAvatarSeed()
      + `?default=404&size=200&random=${Date.now()}`
  }
}

const onAvatarError = () => {
  if (!account.email) return
  account.avatarUrl = createAvatar(pixelArt, { seed: getAvatarSeed() }).toDataUri()
}

const loadProfile = async () => {
  const profile = await fetchJson('/auth/profile')
  account.email = profile.email || ''
  account.joinedAt = profile.created_at ? formatJoinedAt(profile.created_at) : '-'
  updateAvatar()
}

const loadSubscription = async () => {
  const data = await fetchJson('/billing/api/v1/subscription')
  const plan = data.plan
  const intendedPlan = data.intended_plan || data.plan
  const sub = data.subscription
  const usage = data.current_usage || {}

  account.plan = intendedPlan?.name
  account.subscriptionStatus = sub?.paygate_status || null
  account.planTrialHours = plan?.monthly_quota__trial_hours
  account.planQuantity = sub?.quantity

  const creditCents = Math.max(0, -(sub?.paygate_balance_cents || 0))
  account.credit = formatMoney(creditCents)
  account.showCredit = creditCents > 0

  account.isPaid = (plan?.price_cents || 0) > 0
  account.planRecurring = intendedPlan?.recurring ?? false
  account.checkedAutoCancel = sub?.cancel_if_inactive ?? true
  account.paygateAutoRenew = sub?.paygate_auto_renew ?? false
  account.usageMonthStart = usage?.month_start
  account.usageMonthEnd = usage?.month_end
  account.usageLastActivityAt = usage?.last_disk_activity_at
}

const loadStorageQuota = async () => {
  const quota = await fetchJson('/billing/api/v1/quota/storage')
  account.backupUsed = quota.used_s3_cents || 0
  account.backupTotal = quota.total_quota_s3_cents || 0
}

const loadFreeModelQuota = async () => {
  const quota = await fetchJson(`${billingApiPrefix}quota/free-model`)
  account.modelQuotaPercent = percent(quota.used_microdollars, quota.quota_microdollars)
  account.modelQuotaUsedMicrodollars = quota.used_microdollars
  account.modelQuotaMicrodollars = quota.quota_microdollars
  account.modelPackageMultiplier = quota.model_package_multiplier
  account.modelQuotaTokens = quota.used_quota__model_tokens || {}
  account.modelPricing = quota.pricing || {}
}

const loadModelContexts = async () => {
  try {
    account.modelContexts = await fetchJson('/connectors/public/model-context')
  } catch (error) {
    console.error('Failed to load model contexts', error)
  }
}

const loadTrialUsage = async () => {
  const trial = await fetchJson('/billing/api/v1/quota/vps/free-trial-usage')
  account.showTrial = trial.monthly_trial_seconds !== null && trial.monthly_trial_seconds !== undefined
  account.trialUsedSeconds = trial.trial_used_seconds || 0
  account.trialTotalSeconds = trial.monthly_trial_seconds || 0
  account.trialStartedAt = trial.month_trial_started_at || null
  account.trialLoadedAt = Date.now()
}

const loadVpsUsage = async () => {
  const quota = await fetchJson('/billing/api/v1/quota/vps')
  account.vpsQuota = quota.total_vps_units || 0
  let used = 0
  if (provisionApiPrefix) {
    const provisions = await fetchJson(`${provisionApiPrefix}provisions?show_deleted=false&limit=100&page=0`)
    used = (provisions.items || []).reduce((sum, item) => sum + (item.vps_unit || 1), 0)
  }
  account.vpsUsed = used
}

const toggleAutoCancel = async () => {
  try {
    const data = await fetchJson('/billing/api/v1/auto_cancel', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ cancel_if_inactive: account.checkedAutoCancel })
    })
    account.checkedAutoCancel = data.cancel_if_inactive
    toast.add({ severity: 'success', summary: t('success'), detail: t('auto_cancel_update_success'), life: 3000 })
  } catch (error) {
    account.checkedAutoCancel = !account.checkedAutoCancel // revert on fail
    toast.add({ severity: 'error', summary: t('error'), detail: t('auto_cancel_update_failed'), life: 5000 })
    console.error('Failed to update auto cancel setting', error)
  }
}

const loadInvoices = async (page = invoicePage.value) => {
  const data = await fetchJson(`/billing/api/v1/invoices?page=${page}&limit=${invoiceRows}`)
  account.invoices = Array.isArray(data.invoices) ? data.invoices : []
  invoicePage.value = data.page || 0
  invoiceTotalRecords.value = data.total_records || account.invoices.length

  if (invoicePage.value > 0 && account.invoices.length === 0) {
    invoicePage.value = 0
    await loadInvoices(0)
  }
}

const onInvoicePageChange = async (event) => {
  invoicePage.value = event.page
  try {
    await loadInvoices(event.page)
  } catch (error) {
    console.error('Failed to load invoices', error)
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t('err_refresh_failed'),
      life: 5000
    })
  }
}

const loadAccount = async () => {
  if (isLayoutDebug) {
    updateAvatar()
    return
  }

  await Promise.all([
    loadProfile(),
    loadSubscription(),
    loadStorageQuota(),
    loadFreeModelQuota(),
    loadModelContexts(),
    loadTrialUsage(),
    loadVpsUsage(),
    loadInvoices()
  ])
}

const refreshAccount = async () => {
  if (isRefreshing.value) return
  isRefreshing.value = true
  try {
    await loadAccount()
  } catch (error) {
    console.error('Failed to load account', error)
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t('err_refresh_failed'),
      life: 5000
    })
  } finally {
    isRefreshing.value = false
  }
}

const logOff = () => {
  window.location.href = `/u/login?logout=true`
}

const deleteAccountDialogVisible = ref(false)
const isDeletingAccount = ref(false)
const redeemDialog = reactive({
  visible: false,
  code: '',
  valid: null,
  loading: false,
  errorKey: null
})

const showDeleteAccountDialog = () => {
  deleteAccountDialogVisible.value = true
}

const confirmDeleteAccount = async () => {
  isDeletingAccount.value = true
  try {
    const res = await fetchJson('/billing/api/v1/delete_account', { method: 'POST' })
    if (res.pass) {
      logOff()
    } else {
      throw new Error(res.errcode || 'unknown_error')
    }
  } catch (error) {
    toast.add({ severity: 'error', summary: t('error'), detail: t('delete_account_err_' + error.message, { defaultValue: 'Failed to delete account' }), life: 5000 })
    isDeletingAccount.value = false
  }
}

const showRedeemDialog = () => {
  redeemDialog.code = ''
  redeemDialog.valid = null
  redeemDialog.loading = false
  redeemDialog.errorKey = null
  redeemDialog.visible = true
}

const validateInviteCode = async (code) => {
  redeemDialog.loading = true
  try {
    const result = await fetchJson(`/admission/api/v1/code/validate/${encodeURIComponent(code)}`)
    redeemDialog.valid = result.valid === true
    redeemDialog.errorKey = redeemDialog.valid ? null : 'invite_code_wrong'
  } catch (error) {
    redeemDialog.valid = false
    redeemDialog.errorKey = 'invite_code_error'
    console.error('Failed to validate invite code', error)
  } finally {
    redeemDialog.loading = false
  }
}

const onInviteCodeChange = ({ value }) => {
  redeemDialog.code = String(value || '').toUpperCase()
  redeemDialog.valid = null
  redeemDialog.errorKey = null
  if (redeemDialog.code.length === 8) validateInviteCode(redeemDialog.code.trim())
}

const redeemInviteCode = async () => {
  if (redeemDialog.loading) return
  if (!redeemDialog.valid) return

  redeemDialog.loading = true
  try {
    await fetchJson('/admission/api/v1/code/redeem', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ invite_code: redeemDialog.code.trim() })
    })
    toast.add({
      severity: 'success',
      summary: t('success'),
      detail: t('redeem_success'),
      life: 3000
    })
    redeemDialog.visible = false
    await refreshAccount()
  } catch (error) {
    redeemDialog.valid = false
    redeemDialog.errorKey = 'invite_code_error'
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t('redeem_failed'),
      life: 5000
    })
    console.error('Failed to redeem invite code', error)
  } finally {
    redeemDialog.loading = false
  }
}

const modelPackageDialog = reactive({
  visible: false,
  amount: 10,
  loading: false
})

const showModelPackageDialog = () => {
  modelPackageDialog.loading = false
  modelPackageDialog.visible = true
}

const buyModelPackage = async () => {
  modelPackageDialog.loading = true
  // Stripe returns here with ?model_package=success after payment,
  // e.g. /account -> /account?model_package=success
  const successUrl = new URL(window.location.href)
  successUrl.searchParams.set('model_package', 'success')
  try {
    const data = await fetchJson('/billing/api/v1/model-package', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        amount_dollars: modelPackageDialog.amount,
        success_url: successUrl.href,
        cancel_url: window.location.href,
        locale: i18next.resolvedLanguage
      })
    })
    window.location.href = data.checkout_url
  } catch (error) {
    modelPackageDialog.loading = false
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t('model_package_failed'),
      life: 5000
    })
    console.error('Failed to buy model package', error)
  }
}

const showModelPackageSuccess = () => {
  toast.add({
    severity: 'success',
    summary: t('success'),
    detail: t('model_package_success'),
    life: 8000
  })
}

const gotoURouteWithNext = (path) => {
  window.location.href = `/u${path}?next=${encodeURIComponent(window.location.pathname + window.location.search)}`
}

const changePlan = () => {
  window.location.href = '/pricing'
}

const localizedUrl = (url) => {
  if (!url) return url
  const lang = i18next.language || 'en-US'
  return url.includes('?') ? `${url}&locale=${lang}` : `${url}?locale=${lang}`
}

const formatInvoiceDate = (created, includeTime = true) => new Date(created * 1000).toLocaleString(i18next.language, {
  dateStyle: 'medium',
  ...(includeTime ? { timeStyle: 'short' } : {})
})

const invoiceLine = (invoice) => invoice?.lines?.data?.[0] || null

const invoiceLineDescription = (invoice) => invoiceLine(invoice)?.description || null

const formatInvoicePeriod = (invoice) => {
  const period = invoiceLine(invoice)?.period
  return `${formatInvoiceDate(period?.start, false)} - ${formatInvoiceDate(period?.end, false)}`
}

const formatInvoiceAmount = (invoice) => {
  const line = invoiceLine(invoice)
  return new Intl.NumberFormat(undefined, {
    style: 'currency',
    currency: (line?.currency || invoice.currency || 'USD').toUpperCase()
  }).format((line?.amount ?? invoice.amount_paid ?? 0) / 100)
}

const formatInvoicePaidAmount = (invoice) => new Intl.NumberFormat(undefined, {
  style: 'currency',
  currency: (invoice.currency || 'USD').toUpperCase()
}).format((invoice.amount_paid || 0) / 100)

const formatInvoiceStatus = (status) => status.charAt(0).toUpperCase() + status.slice(1)

const invoiceStatusLabel = (status) => t('invoice_status_' + String(status).toLowerCase(), { defaultValue: formatInvoiceStatus(status) })

const invoiceSeverity = (status) => {
  const key = String(status).toLowerCase()
  if (key === 'paid') return 'success'
  if (key === 'open') return 'warn'
  return 'secondary'
}

onMounted(() => {
  if (route.query.model_package === 'success') {
    showModelPackageSuccess()
    const { model_package, ...query } = route.query
    router.replace({ query })
  }
  refreshAccount()
})
</script>

<style scoped>
.account-view {
  width: 100%;
}

.account-card {
  width: 100%;
}

:deep(.account-card > .p-card-body) {
  padding: 0;
}

:deep(.account-card > .p-card-body > .p-card-content) {
  padding: 0;
}

.account-layout {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 1rem;
}

.account-hero,
.summary-tile,
.usage-panel,
.invoice-section {
  border: 1px solid var(--p-surface-200);
  border-radius: var(--p-border-radius);
  background: var(--p-surface-0);
}

.p-dark .account-hero,
.p-dark .summary-tile,
.p-dark .usage-panel,
.p-dark .invoice-section {
  border-color: var(--p-surface-700);
  background: var(--p-surface-900);
}

.account-hero {
  align-items: center;
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  padding: 1rem;
}

.identity-block {
  align-items: center;
  display: flex;
  flex: 1 1 auto;
  gap: 1rem;
  max-width: 100%;
  min-width: 0;
}

.account-avatar {
  background: var(--p-surface-100);
  color: var(--p-text-color-secondary);
  flex: 0 0 auto;
}

.p-dark .account-avatar {
  background: var(--p-surface-800);
}

.avatar-link {
  display: inline-flex;
  text-decoration: none;
}

.identity-copy {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  gap: 0.25rem;
  min-width: 0;
}

.identity-email {
  color: var(--p-text-color);
  font-size: 1.25rem;
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.identity-meta,
.summary-label,
.usage-caption {
  color: var(--p-text-color-secondary);
  font-size: 0.875rem;
}

.identity-meta {
  overflow-wrap: anywhere;
}

.log-off-button {
  align-self: flex-start;
  margin-top: 0.25rem;
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  justify-content: flex-end;
}

.account-card-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 1rem;
}

.summary-tile,
.usage-panel,
.invoice-section {
  padding: 1rem;
}

.summary-tile,
.usage-panel {
  flex: 0 1 calc((100% - 2rem) / 3);
  max-width: calc((100% - 2rem) / 3);
  min-width: 0;
}

@media (max-width: 900px) {
  .summary-tile,
  .usage-panel {
    flex-basis: calc((100% - 1rem) / 2);
    max-width: calc((100% - 1rem) / 2);
  }
}

@media (max-width: 640px) {
  .summary-tile,
  .usage-panel {
    flex-basis: 100%;
    max-width: 100%;
  }
}

.summary-tile {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.plan-note-row {
  align-items: center;
  display: flex;
  gap: 0.75rem;
  justify-content: space-between;
}

.plan-note-row .usage-caption {
  min-width: 0;
}

.plan-action-button {
  flex: 0 0 auto;
  padding: 0;
}

.summary-value-row,
.panel-heading,
.section-heading {
  align-items: center;
  display: flex;
  justify-content: space-between;
  gap: 1rem;
}

.summary-value {
  color: var(--p-text-color);
  font-size: 1.15rem;
  font-weight: 700;
}

.usage-panel {
  display: flex;
  flex-direction: column;
  gap: 0.875rem;
}

.model-quota-panel {
  flex-basis: 100%;
  max-width: 100%;
}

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

.panel-heading h3,
.section-heading h3 {
  color: var(--p-text-color);
  font-size: 1rem;
  font-weight: 700;
  margin: 0;
}

.usage-percent {
  color: var(--p-primary-color);
  font-weight: 700;
}

.usage-progress {
  height: 0.75rem;
}

.invoice-section {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.invoice-paginator {
  align-self: center;
}

.invoice-amount-help {
  color: var(--p-text-color-secondary);
  font-size: 0.85rem;
}

.invoice-amount-header {
  align-items: center;
  display: inline-flex;
  gap: 0.35rem;
  font-weight: 700;
}

.invoice-action-header {
  display: flex;
  font-weight: 700;
  justify-content: center;
  text-align: center;
  width: 100%;
}

:deep(.invoice-action-cell) {
  text-align: center;
}

.invoice-actions {
  align-items: center;
  display: flex;
  gap: 0.25rem;
  justify-content: center;
  width: 100%;
}

.invoice-empty {
  color: var(--p-text-color-secondary);
  padding: 1rem;
  text-align: center;
}

.w-full {
  width: 100%;
}

@media (max-width: 640px) {
  .account-hero,
  .summary-value-row,
  .panel-heading,
  .section-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .hero-actions {
    justify-content: flex-end;
    width: 100%;
  }

  .account-action-button {
    flex: 0 0 auto;
  }

  .invoice-paginator {
    align-self: center;
  }
}
</style>
