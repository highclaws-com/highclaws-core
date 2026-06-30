<template>
  <div class="account-view">
    <Card class="account-card">
      <template #content>
        <div class="account-layout">
          <section class="account-hero">
            <div class="identity-block">
              <Avatar :label="avatarLabel" shape="circle" size="xlarge" class="account-avatar" />
              <div class="identity-copy">
                <div class="identity-email">{{ account.email }}</div>
                <div class="identity-meta">Joined {{ account.joinedAt }}</div>
              </div>
            </div>

            <div class="hero-actions">
              <Button label="Log Off" icon="pi pi-sign-out" severity="secondary" outlined />
              <Button
                type="button"
                icon="pi pi-ellipsis-v"
                severity="secondary"
                text
                rounded
                @click="openActionMenu"
              />
            </div>
          </section>

          <Popover ref="actionPopover">
            <div class="popover-menu">
              <div class="popover-menu-item">
                <i class="pi pi-credit-card" />
                <span>Change Plan</span>
              </div>
              <div class="popover-menu-item">
                <i class="pi pi-ban" />
                <span>Cancel Plan</span>
              </div>
              <div class="popover-separator" />
              <div class="popover-menu-item">
                <i class="pi pi-envelope" />
                <span>Change Email</span>
              </div>
              <div class="popover-menu-item">
                <i class="pi pi-link" />
                <span>Bind Account</span>
              </div>
              <div class="popover-separator" />
              <div class="popover-menu-item danger">
                <i class="pi pi-trash" />
                <span>Delete Account</span>
              </div>
            </div>
          </Popover>

          <section class="summary-grid">
            <div class="summary-tile">
              <span class="summary-label">Plan</span>
              <div class="summary-value-row">
                <span class="summary-value">{{ account.plan }}</span>
                <Tag :value="account.planStatus" severity="success" rounded />
              </div>
            </div>

            <div class="summary-tile">
              <span class="summary-label">Current balance</span>
              <span class="summary-value">{{ account.balance }}</span>
            </div>

            <div class="summary-tile">
              <span class="summary-label">Quota</span>
              <span class="summary-value">{{ account.quotaLabel }}</span>
            </div>
          </section>

          <section class="usage-grid">
            <div class="usage-panel">
              <div class="panel-heading">
                <div>
                  <h3>Backup usage</h3>
                  <p>Monthly storage budget</p>
                </div>
                <span class="usage-percent">{{ backupPercent }}%</span>
              </div>
              <ProgressBar :value="backupPercent" :showValue="false" class="usage-progress" />
              <div class="usage-caption">{{ account.backupUsageLabel }}</div>
            </div>

            <div class="usage-panel">
              <div class="panel-heading">
                <div>
                  <h3>Trial hours</h3>
                  <p>Free compute trial</p>
                </div>
                <span class="usage-percent">{{ trialPercent }}%</span>
              </div>
              <ProgressBar :value="trialPercent" :showValue="false" class="usage-progress" />
              <div class="usage-caption">{{ account.trialUsageLabel }}</div>
            </div>

            <div class="usage-panel vps-panel">
              <div class="panel-heading">
                <div>
                  <h3>VPS usage</h3>
                  <p>Active compute units</p>
                </div>
                <span class="usage-percent">{{ account.vpsUsageLabel }}</span>
              </div>
              <ProgressBar :value="vpsPercent" :showValue="false" class="usage-progress" />
              <div class="usage-caption">{{ account.vpsUsageCaption }}</div>
            </div>
          </section>

          <section class="invoice-section">
            <div class="section-heading">
              <div>
                <h3>Payment invoices</h3>
                <p>Recent payment history</p>
              </div>
              <Button icon="pi pi-refresh" severity="secondary" text rounded />
            </div>

            <DataTable :value="visibleInvoices" class="w-full" stripedRows>
              <Column field="date" header="Date" style="min-width: 130px" />
              <Column field="description" header="Description" style="min-width: 180px" />
              <Column field="amount" header="Amount" style="min-width: 110px" />
              <Column field="status" header="Status" style="min-width: 110px">
                <template #body="slotProps">
                  <Tag :value="slotProps.data.status" :severity="invoiceSeverity(slotProps.data.status)" rounded />
                </template>
              </Column>
            </DataTable>

            <Paginator
              :rows="invoiceRows"
              :totalRecords="account.invoices.length"
              :first="invoiceFirst"
              @page="onInvoicePage"
              class="invoice-paginator"
            />
          </section>
        </div>
      </template>
    </Card>
  </div>
</template>

<script setup>
import { computed, nextTick, reactive, ref } from 'vue'

import Avatar from 'primevue/avatar'
import Button from 'primevue/button'
import Card from 'primevue/card'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Paginator from 'primevue/paginator'
import Popover from 'primevue/popover'
import ProgressBar from 'primevue/progressbar'
import Tag from 'primevue/tag'

const actionPopover = ref()
const invoiceFirst = ref(0)
const invoiceRows = ref(4)

const account = reactive({
  email: 'ada@example.com',
  joinedAt: 'June 2026',
  plan: 'Free Trial',
  planStatus: 'Active',
  balance: '$18.40',
  quotaLabel: '1 sandbox, 2 compute units',
  backupUsed: 42,
  backupTotal: 100,
  backupUsageLabel: '42% of monthly backup capacity used',
  trialUsedSeconds: 5.5 * 60 * 60,
  trialTotalSeconds: 24 * 60 * 60,
  trialUsageLabel: '5.5 of 24 hours used',
  vpsUsed: 1,
  vpsQuota: 2,
  vpsUsageLabel: '1 / 2',
  vpsUsageCaption: '1 active compute unit out of 2 available',
  invoices: [
    { id: 'in_001', date: '2026-06-24', description: 'Free Trial credit', amount: '$0.00', status: 'Paid' },
    { id: 'in_002', date: '2026-06-10', description: 'Storage balance top-up', amount: '$10.00', status: 'Paid' },
    { id: 'in_003', date: '2026-05-18', description: 'Standard plan', amount: '$12.00', status: 'Paid' },
    { id: 'in_004', date: '2026-04-18', description: 'Standard plan', amount: '$12.00', status: 'Paid' },
    { id: 'in_005', date: '2026-03-18', description: 'Standard plan', amount: '$12.00', status: 'Paid' },
    { id: 'in_006', date: '2026-02-18', description: 'Standard plan', amount: '$12.00', status: 'Paid' }
  ]
})

const avatarLabel = computed(() => account.email.slice(0, 1).toUpperCase())
const backupPercent = computed(() => Math.round((account.backupUsed / account.backupTotal) * 100))
const trialPercent = computed(() => Math.round((account.trialUsedSeconds / account.trialTotalSeconds) * 100))
const vpsPercent = computed(() => Math.round((account.vpsUsed / account.vpsQuota) * 100))
const visibleInvoices = computed(() => account.invoices.slice(invoiceFirst.value, invoiceFirst.value + invoiceRows.value))

const openActionMenu = async (event) => {
  actionPopover.value.hide()
  await nextTick()
  actionPopover.value.show(event)
}

const onInvoicePage = (event) => {
  invoiceFirst.value = event.first
  invoiceRows.value = event.rows
}

const invoiceSeverity = (status) => {
  if (status === 'Paid') return 'success'
  if (status === 'Open') return 'warn'
  return 'secondary'
}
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
  gap: 1rem;
  min-width: 0;
}

.account-avatar {
  background: var(--p-primary-color);
  color: var(--p-primary-contrast-color);
  flex: 0 0 auto;
}

.identity-copy {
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
.panel-heading p,
.section-heading p,
.usage-caption {
  color: var(--p-text-color-secondary);
  font-size: 0.875rem;
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  justify-content: flex-end;
}

.summary-grid,
.usage-grid {
  display: grid;
  gap: 1rem;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.summary-tile,
.usage-panel,
.invoice-section {
  padding: 1rem;
}

.summary-tile {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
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

.panel-heading h3,
.section-heading h3 {
  color: var(--p-text-color);
  font-size: 1rem;
  font-weight: 700;
  margin: 0;
}

.panel-heading p,
.section-heading p {
  margin: 0.25rem 0 0;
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
  align-self: flex-end;
}

.popover-menu {
  display: flex;
  flex-direction: column;
  min-width: 10rem;
  gap: 0.125rem;
}

.popover-menu-item {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  padding: 0.5rem 0.75rem;
  border-radius: 0.375rem;
  cursor: pointer;
  font-size: 0.875rem;
  color: var(--p-text-color);
  transition: background 0.15s;
}

.popover-menu-item:hover {
  background: var(--p-surface-100);
}

.p-dark .popover-menu-item:hover {
  background: var(--p-surface-700);
}

.popover-menu-item.danger {
  color: var(--p-red-500);
}

.popover-separator {
  height: 1px;
  background: var(--p-surface-200);
  margin: 0.25rem 0;
}

.p-dark .popover-separator {
  background: var(--p-surface-700);
}

.w-full {
  width: 100%;
}

@media (max-width: 900px) {
  .summary-grid,
  .usage-grid {
    grid-template-columns: 1fr;
  }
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
    justify-content: stretch;
    width: 100%;
  }

  .hero-actions :deep(.p-button) {
    flex: 1;
  }

  .invoice-paginator {
    align-self: stretch;
  }
}
</style>
