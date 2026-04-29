<template>
  <Toast />
  <div class="connectors-view">
    <Toolbar class="connectors-toolbar">
      <template #start>
        <div class="flex items-center gap-4">
          <i :class="activeTabKey === 'Models' ? 'pi pi-microchip-ai' : 'pi pi-link'" class="toolbar-icon"></i>
          <SelectButton v-model="activeTab" :options="tabOptions" :allowEmpty="false" @change="onTabChange" />
        </div>
      </template>
      <template #end>
        <div class="flex gap-2">
          <Button :label="$t('refresh')" icon="pi pi-refresh" severity="secondary" @click="refreshList" />
          <Button :label="$t('create')" icon="pi pi-plus" severity="primary" @click="onCreateClick" />
        </div>
      </template>
    </Toolbar>

    <div class="table-container">
      <!-- Models Table -->
      <DataTable v-if="activeTabKey === 'Models'" :value="paginatedModels" class="w-full" stripedRows>
        <Column field="name" style="min-width: 180px">
          <template #header>
            <div class="cursor-pointer flex items-center gap-2" @click="toggleSort('name')" style="font-weight: 700;">
              <i :class="sortIcon('name')"></i>
              <span>{{ $t('instance') }}</span>
            </div>
          </template>
          <template #body="slotProps">
            <span v-if="editingId !== slotProps.data.id"
              class="editable-name"
              v-tooltip.top="$t('rename')"
              @click="startEditing(slotProps.data)"
            >
              {{ slotProps.data.name }}
            </span>
            <InputText
              v-else
              v-model="editingName"
              class="editable-input"
              v-focus
              @blur="stopEditing(slotProps.data)"
              @keydown.enter="stopEditing(slotProps.data)"
              @keydown.stop
              @click.stop
            />
          </template>
        </Column>

        <Column field="created_at" style="min-width: 150px">
          <template #header>
            <div class="cursor-pointer" style="display: flex; align-items: center; gap: 0.5rem; font-weight: 700;" @click="toggleSort('created_at')">
              <i :class="sortIcon('created_at')"></i>
              <span>{{ $t('created_at') }}</span>
              <Button
                type="button"
                :icon="showDetailedCreatedAt ? 'pi pi-calendar' : 'pi pi-clock'"
                @click.stop="showDetailedCreatedAt = !showDetailedCreatedAt"
                v-tooltip.top="$t('toggle_time_format')"
                severity="secondary"
                text
                rounded
                style="width: 2rem; height: 2rem; padding: 0;"
              />
            </div>
          </template>
          <template #body="slotProps">
            <span v-if="!showDetailedCreatedAt">{{ formatTimeAgo(slotProps.data.created_at) }}</span>
            <span v-else>{{ formatDetailedTime(slotProps.data.created_at) }}</span>
          </template>
        </Column>

        <Column field="modified_at" style="min-width: 150px">
          <template #header>
            <div class="cursor-pointer" style="display: flex; align-items: center; gap: 0.5rem; font-weight: 700;" @click="toggleSort('modified_at')">
              <i :class="sortIcon('modified_at')"></i>
              <span>{{ $t('modified_at') }}</span>
              <Button
                type="button"
                :icon="showDetailedModifiedAt ? 'pi pi-calendar' : 'pi pi-clock'"
                @click.stop="showDetailedModifiedAt = !showDetailedModifiedAt"
                v-tooltip.top="$t('toggle_time_format')"
                severity="secondary"
                text
                rounded
                style="width: 2rem; height: 2rem; padding: 0;"
              />
            </div>
          </template>
          <template #body="slotProps">
            <span v-if="!showDetailedModifiedAt">{{ formatTimeAgo(slotProps.data.modified_at) }}</span>
            <span v-else>{{ formatDetailedTime(slotProps.data.modified_at) }}</span>
          </template>
        </Column>

        <Column field="used_by" style="min-width: 140px">
          <template #header>
            <span style="font-weight: 700;">{{ $t('used_by') }}</span>
          </template>
          <template #body="slotProps">
            <Tag v-for="s in slotProps.data.used_by" :key="s" :value="s" severity="secondary" rounded class="mr-1" />
          </template>
        </Column>

        <Column id="action" style="width: 5%; min-width: 60px">
          <template #body="slotProps">
            <div class="action-buttons">
              <Button
                type="button"
                icon="pi pi-ellipsis-v"
                severity="secondary"
                text
                rounded
                @click="openActionMenu($event, slotProps.data)"
              />
            </div>
          </template>
        </Column>
      </DataTable>

      <!-- Connectors Table -->
      <DataTable v-else :value="paginatedConnectors" class="w-full" stripedRows>
        <Column field="name" style="min-width: 180px">
          <template #header>
            <div class="cursor-pointer flex items-center gap-2" @click="toggleSort('name')" style="font-weight: 700;">
              <i :class="sortIcon('name')"></i>
              <span>{{ $t('instance') }}</span>
            </div>
          </template>
          <template #body="slotProps">
            <span v-if="editingId !== slotProps.data.id"
              class="editable-name"
              v-tooltip.top="$t('rename')"
              @click="startEditing(slotProps.data)"
            >
              {{ slotProps.data.name }}
            </span>
            <InputText
              v-else
              v-model="editingName"
              class="editable-input"
              v-focus
              @blur="stopEditing(slotProps.data)"
              @keydown.enter="stopEditing(slotProps.data)"
              @keydown.stop
              @click.stop
            />
          </template>
        </Column>

        <Column field="created_at" style="min-width: 150px">
          <template #header>
            <div class="cursor-pointer" style="display: flex; align-items: center; gap: 0.5rem; font-weight: 700;" @click="toggleSort('created_at')">
              <i :class="sortIcon('created_at')"></i>
              <span>{{ $t('created_at') }}</span>
              <Button
                type="button"
                :icon="showDetailedCreatedAt ? 'pi pi-calendar' : 'pi pi-clock'"
                @click.stop="showDetailedCreatedAt = !showDetailedCreatedAt"
                v-tooltip.top="$t('toggle_time_format')"
                severity="secondary"
                text
                rounded
                style="width: 2rem; height: 2rem; padding: 0;"
              />
            </div>
          </template>
          <template #body="slotProps">
            <span v-if="!showDetailedCreatedAt">{{ formatTimeAgo(slotProps.data.created_at) }}</span>
            <span v-else>{{ formatDetailedTime(slotProps.data.created_at) }}</span>
          </template>
        </Column>

        <Column field="modified_at" style="min-width: 150px">
          <template #header>
            <div class="cursor-pointer" style="display: flex; align-items: center; gap: 0.5rem; font-weight: 700;" @click="toggleSort('modified_at')">
              <i :class="sortIcon('modified_at')"></i>
              <span>{{ $t('modified_at') }}</span>
              <Button
                type="button"
                :icon="showDetailedModifiedAt ? 'pi pi-calendar' : 'pi pi-clock'"
                @click.stop="showDetailedModifiedAt = !showDetailedModifiedAt"
                v-tooltip.top="$t('toggle_time_format')"
                severity="secondary"
                text
                rounded
                style="width: 2rem; height: 2rem; padding: 0;"
              />
            </div>
          </template>
          <template #body="slotProps">
            <span v-if="!showDetailedModifiedAt">{{ formatTimeAgo(slotProps.data.modified_at) }}</span>
            <span v-else>{{ formatDetailedTime(slotProps.data.modified_at) }}</span>
          </template>
        </Column>

        <Column field="token" style="min-width: 160px">
          <template #header>
            <span style="font-weight: 700;">{{ $t('token') }}</span>
          </template>
          <template #body="slotProps">
            <code class="masked-token">{{ maskToken(slotProps.data.token) }}</code>
          </template>
        </Column>

        <Column field="used_by" style="min-width: 140px">
          <template #header>
            <span style="font-weight: 700;">{{ $t('used_by') }}</span>
          </template>
          <template #body="slotProps">
            <Tag v-for="s in slotProps.data.used_by" :key="s" :value="s" severity="secondary" rounded class="mr-1" />
          </template>
        </Column>

        <Column id="action" style="width: 5%; min-width: 60px">
          <template #body="slotProps">
            <div class="action-buttons">
              <Button
                type="button"
                icon="pi pi-ellipsis-v"
                severity="secondary"
                text
                rounded
                @click="openActionMenu($event, slotProps.data)"
              />
            </div>
          </template>
        </Column>
      </DataTable>

      <Paginator
        v-if="activeTotalRecords > itemsPerPage"
        :rows="itemsPerPage"
        :totalRecords="activeTotalRecords"
        :first="currentPage * itemsPerPage"
        @page="onPageChange"
        :template="{ default: 'PrevPageLink PageLinks NextPageLink' }"
      />

      <!-- Action Popover -->
      <Popover ref="actionPopover">
        <div class="popover-menu">
          <div class="popover-menu-item danger" @click="onDeleteClick">
            <i class="pi pi-trash" />
            <span>{{ $t('delete') }}</span>
          </div>
        </div>
      </Popover>

      <!-- Create Dialog -->
      <Dialog v-model:visible="createForm.visible" modal :header="$t('create')" :style="{ width: '28rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
          <label for="item_name" class="font-semibold">{{ $t('name') }}</label>
          <InputText id="item_name" v-model="createForm.name" autocomplete="off"
                    :invalid="!!createForm.error" @update:modelValue="validateName"
                    autofocus @keydown.enter="onCreateConfirm" />
          <Message v-if="createForm.error" size="small" severity="error" variant="simple">
            {{ createForm.error }}
          </Message>
          <small v-else class="text-surface-500 dark:text-surface-400">{{ $t('enter_name') }}</small>
        </div>
        <div class="flex" style="gap: 2rem; justify-content: center;">
          <Button type="button" :label="$t('cancel')" severity="secondary" @click="createForm.visible = false" :disabled="createForm.loading"></Button>
          <Button type="button" :label="$t('create')" @click="onCreateConfirm"
            :disabled="!!createForm.error || !createForm.name" :loading="createForm.loading"></Button>
        </div>
      </Dialog>

      <!-- Confirm Delete Dialog -->
      <Dialog v-model:visible="confirmDialog.visible" modal :header="$t('delete')" :style="{ width: '32rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
          <span style="word-break: break-word; line-height: 1.6;" v-html="$t('confirm_delete_prompt', { subject: confirmDialog.subject })"></span>
          <Message v-if="confirmDialog.error" size="small" severity="error" variant="simple" class="mt-2">
            {{ confirmDialog.error }}
          </Message>
        </div>
        <div class="flex" style="gap: 2rem; justify-content: center;">
          <Button type="button" :label="$t('cancel')" severity="secondary" @click="confirmDialog.visible = false" :disabled="confirmDialog.loading"></Button>
          <Button type="button" :label="$t('confirm')" severity="danger" :loading="confirmDialog.loading"
                  @click="onConfirmDelete" autofocus></Button>
        </div>
      </Dialog>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, nextTick } from 'vue'
import dayjs from 'dayjs'
import { useTranslation } from 'i18next-vue'
import Toolbar from 'primevue/toolbar'
import Button from 'primevue/button'
import DataTable from 'primevue/datatable'
import Column from 'primevue/column'
import Tag from 'primevue/tag'
import SelectButton from 'primevue/selectbutton'
import Popover from 'primevue/popover'
import Tooltip from 'primevue/tooltip'
import InputText from 'primevue/inputtext'
import Dialog from 'primevue/dialog'
import Message from 'primevue/message'
import Toast from 'primevue/toast'
import Paginator from 'primevue/paginator'
import { useToast } from 'primevue/usetoast'
import { z } from 'zod'

const { t, i18next } = useTranslation()
const toast = useToast()

// --- Tab Switching ---
const activeTabKey = ref('Models')
const tabOptions = computed(() => [t('models'), t('im_connectors')])
const activeTab = computed(() => activeTabKey.value === 'Models' ? t('models') : t('im_connectors'))

const onTabChange = (e) => {
  activeTabKey.value = e.value === t('models') ? 'Models' : 'Connectors'
  currentPage.value = 0
  sortField.value = 'created_at'
  sortOrder.value = -1
  editingId.value = null
}

// --- Formatters ---
const formatTimeAgo = (date) => {
  if (!date) return ''
  const _lang = i18next.language
  return dayjs(date).fromNow()
}

const formatDetailedTime = (date) => {
  if (!date) return ''
  return new Date(date).toLocaleString(i18next.language)
}

const maskToken = (token) => {
  if (!token || token.length < 8) return '****'
  return token.slice(0, 4) + '****' + token.slice(-4)
}

// --- Mock Data: Models ---
const mockModels = [
  {
    id: 'm1',
    name: 'gpt-4o',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 14).toISOString(),
    modified_at: new Date(Date.now() - 1000 * 60 * 60 * 2).toISOString(),
    used_by: ['Sandbox A', 'Sandbox C']
  },
  {
    id: 'm2',
    name: 'claude-sonnet',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 7).toISOString(),
    modified_at: new Date(Date.now() - 1000 * 60 * 60 * 24).toISOString(),
    used_by: ['Sandbox B']
  },
  {
    id: 'm3',
    name: 'gemini-pro',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 30).toISOString(),
    modified_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 5).toISOString(),
    used_by: []
  },
  {
    id: 'm4',
    name: 'deepseek-v3',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 3).toISOString(),
    modified_at: new Date(Date.now() - 1000 * 60 * 30).toISOString(),
    used_by: ['Sandbox E']
  }
]

// --- Mock Data: Connectors ---
const mockConnectors = [
  {
    id: 'c1',
    name: 'telegram-prod',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 7).toISOString(),
    modified_at: new Date(Date.now() - 1000 * 60 * 60 * 2).toISOString(),
    token: 'sk-abc1234567890xyz',
    used_by: ['Sandbox A']
  },
  {
    id: 'c2',
    name: 'discord-staging',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 30).toISOString(),
    modified_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 3).toISOString(),
    token: 'tok_9876543210abcdef',
    used_by: ['Sandbox B']
  },
  {
    id: 'c3',
    name: 'slack-dev',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 3).toISOString(),
    modified_at: new Date(Date.now() - 1000 * 60 * 15).toISOString(),
    token: 'xoxb-slack-token-1234',
    used_by: ['Sandbox A', 'Sandbox C']
  },
  {
    id: 'c4',
    name: 'whatsapp-main',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 60).toISOString(),
    modified_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 10).toISOString(),
    token: 'wa_secret_key_abcd1234',
    used_by: []
  },
  {
    id: 'c5',
    name: 'telegram-alerts',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 2).toISOString(),
    modified_at: new Date(Date.now() - 1000 * 60 * 60).toISOString(),
    token: 'sk-alert-998877665544',
    used_by: ['Sandbox E']
  },
  {
    id: 'c6',
    name: 'discord-notif',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 14).toISOString(),
    modified_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 5).toISOString(),
    token: 'tok_notif_aabbccdd1122',
    used_by: ['Sandbox B', 'Sandbox D']
  }
]

const allModels = ref([...mockModels])
const allConnectors = ref([...mockConnectors])

// --- Sorting ---
const sortField = ref('created_at')
const sortOrder = ref(-1)

const buildSorted = (source) => {
  const items = [...source]
  items.sort((a, b) => {
    let valA = a[sortField.value]
    let valB = b[sortField.value]
    if (sortField.value === 'name') {
      valA = (valA || '').toLowerCase()
      valB = (valB || '').toLowerCase()
      return sortOrder.value * valA.localeCompare(valB)
    }
    valA = new Date(valA || 0).getTime()
    valB = new Date(valB || 0).getTime()
    return sortOrder.value * (valA - valB)
  })
  return items
}

const sortedModels = computed(() => buildSorted(allModels.value))
const sortedConnectors = computed(() => buildSorted(allConnectors.value))

const toggleSort = (field) => {
  if (sortField.value === field) {
    sortOrder.value = sortOrder.value === 1 ? -1 : 1
  } else {
    sortField.value = field
    sortOrder.value = field === 'created_at' ? -1 : 1
  }
  currentPage.value = 0
}

const sortIcon = (field) => {
  if (sortField.value !== field) return 'pi pi-sort text-surface-400'
  return sortOrder.value === 1
    ? 'pi pi-sort-amount-up-alt text-primary-500'
    : 'pi pi-sort-amount-down text-primary-500'
}

// --- Pagination ---
const itemsPerPage = ref(10)
const currentPage = ref(0)

const activeTotalRecords = computed(() =>
  activeTabKey.value === 'Models' ? sortedModels.value.length : sortedConnectors.value.length
)

const paginatedModels = computed(() => {
  const start = currentPage.value * itemsPerPage.value
  return sortedModels.value.slice(start, start + itemsPerPage.value)
})

const paginatedConnectors = computed(() => {
  const start = currentPage.value * itemsPerPage.value
  return sortedConnectors.value.slice(start, start + itemsPerPage.value)
})

const onPageChange = (event) => {
  currentPage.value = event.page
}

// --- Tooltip & Focus ---
const vTooltip = Tooltip
const vFocus = {
  mounted: (el) => {
    if (el.tagName === 'INPUT') {
      el.focus()
    } else {
      const input = el.querySelector('input')
      if (input) input.focus()
      else el.focus()
    }
  }
}

// --- Inline Editing ---
const showDetailedCreatedAt = ref(false)
const showDetailedModifiedAt = ref(false)
const editingId = ref(null)
const editingName = ref('')

const nameSchema = z.string()
  .min(1, { message: 'err_name_required' })
  .max(32, { message: 'err_name_too_long' })
  .regex(/^[\w-]+$/, { message: 'err_name_invalid_format' })

const startEditing = (item) => {
  editingId.value = item.id
  editingName.value = item.name
}

const stopEditing = (item) => {
  if (editingId.value !== item.id) return
  editingId.value = null

  const oldName = item.name
  const newName = editingName.value
  if (newName === oldName) return

  const result = nameSchema.safeParse(newName)
  if (!result.success) {
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t(result.error.issues[0].message),
      life: 5000
    })
    return
  }

  item.name = newName
  toast.add({
    severity: 'success',
    summary: t('success'),
    detail: t('rename') + ' OK',
    life: 3000
  })
}

// --- Action Popover ---
const actionPopover = ref()
const selectedItem = ref(null)

const openActionMenu = async (event, item) => {
  selectedItem.value = item
  actionPopover.value.hide()
  await nextTick()
  actionPopover.value.show(event)
}

const onDeleteClick = () => {
  actionPopover.value.hide()
  confirmDialog.subject = selectedItem.value.name
  confirmDialog.error = null
  confirmDialog.loading = false
  confirmDialog.visible = true
}

// --- Create Dialog ---
const createForm = reactive({
  visible: false,
  name: '',
  error: null,
  loading: false
})

const validateName = () => {
  const result = nameSchema.safeParse(createForm.name)
  if (!result.success) {
    createForm.error = t(result.error.issues[0].message)
    return false
  }
  createForm.error = null
  return true
}

const onCreateClick = () => {
  createForm.name = ''
  createForm.error = null
  createForm.loading = false
  createForm.visible = true
}

const onCreateConfirm = () => {
  if (!validateName() || !createForm.name) return
  createForm.loading = true

    if (activeTabKey.value === 'Models') {
      const newItem = {
        id: 'm' + Date.now(),
      name: createForm.name,
      created_at: new Date().toISOString(),
      modified_at: new Date().toISOString(),
      used_by: []
    }
    setTimeout(() => {
      allModels.value.unshift(newItem)
      createForm.visible = false
      createForm.loading = false
      toast.add({ severity: 'success', summary: t('success'), detail: t('create') + ' OK', life: 3000 })
    }, 500)
  } else {
    const newItem = {
      id: 'c' + Date.now(),
      name: createForm.name,
      created_at: new Date().toISOString(),
      modified_at: new Date().toISOString(),
      token: 'sk-' + Math.random().toString(36).slice(2, 18),
      used_by: []
    }
    setTimeout(() => {
      allConnectors.value.unshift(newItem)
      createForm.visible = false
      createForm.loading = false
      toast.add({ severity: 'success', summary: t('success'), detail: t('create') + ' OK', life: 3000 })
    }, 500)
  }
}

// --- Confirm Delete Dialog ---
const confirmDialog = reactive({
  visible: false,
  subject: '',
  loading: false,
  error: null
})

const onConfirmDelete = () => {
  confirmDialog.loading = true
  setTimeout(() => {
    if (activeTabKey.value === 'Models') {
      const idx = allModels.value.findIndex(m => m.id === selectedItem.value?.id)
      if (idx !== -1) allModels.value.splice(idx, 1)
    } else {
      const idx = allConnectors.value.findIndex(c => c.id === selectedItem.value?.id)
      if (idx !== -1) allConnectors.value.splice(idx, 1)
    }
    confirmDialog.visible = false
    confirmDialog.loading = false
    toast.add({ severity: 'success', summary: t('success'), detail: t('delete') + ' OK', life: 3000 })
  }, 500)
}

const refreshList = () => {
  toast.add({ severity: 'info', summary: t('info'), detail: t('refresh') + ' OK', life: 2000 })
}
</script>

<style scoped>
.connectors-view {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.toolbar-icon {
  font-size: 1.25rem;
  display: flex;
  align-items: center;
  justify-content: center;
}

.connectors-toolbar {
  border-radius: 0.5rem;
}

.table-container {
  width: 100%;
}

.w-full {
  width: 100%;
}

.mr-1 {
  margin-right: 0.25rem;
}

.editable-name {
  border-bottom: 1px dashed var(--p-text-muted-color);
  cursor: pointer;
  transition: border-color 0.2s, color 0.2s;
}

.editable-name:hover {
  color: var(--p-primary-color);
  border-bottom-color: var(--p-primary-color);
}

:deep(.editable-input) {
  padding: 0 0.25rem;
  width: 120px;
  border: none !important;
  border-bottom: 1px solid var(--p-primary-color) !important;
  border-radius: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
  outline: none !important;
  font-size: inherit;
  color: var(--p-text-color);
}

:deep(.editable-input:focus) {
  box-shadow: none !important;
  border-bottom: 2px solid var(--p-primary-color) !important;
}

.masked-token {
  font-family: monospace;
  font-size: 0.85rem;
  color: var(--p-text-muted-color);
  background: var(--p-surface-100);
  padding: 0.15rem 0.4rem;
  border-radius: 0.25rem;
}

.p-dark .masked-token {
  background: var(--p-surface-800);
}

.action-buttons {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  width: 100%;
}

/* Popover menu styles */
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
</style>
