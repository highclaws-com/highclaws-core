<template>
  <div class="sandbox-view">
    <Toolbar class="sandbox-toolbar">
      <template #start>
        <!-- other tools could go here -->
      </template>
      <template #end>
        <Button :label="$t('create')" icon="pi pi-plus" severity="primary" @click="createSandbox" />
      </template>
    </Toolbar>

    <div class="tree-container">
      <TreeTable :value="nodes" class="w-full">
        <Column field="name" :header="$t('instance')" expander style="min-width: 200px">
          <template #body="slotProps">
            {{ $t(slotProps.node.data.type) }} {{ slotProps.node.data.name }}
          </template>
        </Column>
        <Column field="created_at" :header="$t('created_at')" style="min-width: 150px" />
        <Column field="status" :header="$t('status')" style="min-width: 100px">
          <template #body="slotProps">
            <Tag :severity="statusSeverity(slotProps.node.data.status)" :value="$t('status_' + slotProps.node.data.status)" />
          </template>
        </Column>
        <Column style="min-width: 80px">
          <template #body="slotProps">
            <Button
              v-if="slotProps.node.data.type === 'sandbox' && slotProps.node.data.connectors && slotProps.node.data.connectors.length > 0"
              type="button"
              icon="pi pi-comments"
              severity="secondary"
              text
              rounded
              @click="openConnectorMenu($event, slotProps.node.data.connectors)"
            />
            <Button
              v-else-if="slotProps.node.data.type === 'worktree'"
              type="button"
              icon="pi pi-ellipsis-v"
              severity="secondary"
              text
              rounded
              @click="openWorktreeMenu($event, slotProps.node)"
            />
            <span v-else class="text-muted">-</span>
          </template>
        </Column>
      </TreeTable>

      <!-- Connector Popover -->
      <Popover ref="connectorPopover">
        <div class="popover-menu">
          <div
            v-for="item in activeConnectors"
            :key="item.key"
            class="popover-menu-item"
            @click="item.command(); connectorPopover.hide()"
          >
            <i :class="item.icon" />
            <span>{{ item.label }}</span>
          </div>
        </div>
      </Popover>

      <!-- Worktree Popover -->
      <Popover ref="worktreePopover">
        <div class="popover-menu">
          <template v-for="item in activeWorktreeItems" :key="item.key">
            <div v-if="item.separator" class="popover-separator" />
            <div
              v-else
              class="popover-menu-item"
              :class="{ disabled: item.disabled, danger: item.danger }"
              @click="!item.disabled && (item.command(), worktreePopover.hide())"
            >
              <i :class="item.icon" />
              <span>{{ item.label }}</span>
            </div>
          </template>
        </div>
      </Popover>

      <!-- Dialogs for Worktree Actions -->
      <Dialog v-model:visible="cloneDialogVisible" :header="$t('clone_worktree')" :style="{ width: '25rem' }">
        <div class="p-fluid">
          <div class="p-field">
            <label for="cloneName">{{ $t('name') }}</label>
            <InputText id="cloneName" v-model="cloneName" />
          </div>
        </div>
        <template #footer>
          <Button :label="$t('cancel')" icon="pi pi-times" text @click="cloneDialogVisible = false" />
          <Button :label="$t('clone')" icon="pi pi-copy" @click="confirmClone" />
        </template>
      </Dialog>

      <Dialog v-model:visible="renameDialogVisible" :header="$t('rename_worktree')" :style="{ width: '25rem' }">
        <div class="p-fluid">
          <div class="p-field">
            <label for="newName">{{ $t('name') }}</label>
            <InputText id="newName" v-model="newName" />
          </div>
        </div>
        <template #footer>
          <Button :label="$t('cancel')" icon="pi pi-times" text @click="renameDialogVisible = false" />
          <Button :label="$t('save')" icon="pi pi-check" @click="confirmRename" />
        </template>
      </Dialog>

      <Dialog v-model:visible="removeDialogVisible" :header="$t('remove_worktree')" :style="{ width: '25rem' }" :closable="false">
        <div class="flex align-items-center justify-content-center">
          <i class="pi pi-exclamation-triangle mr-3" style="font-size: 2rem" />
          <span>{{ $t('confirm_remove_worktree', { name: selectedWorktree?.name }) }}</span>
        </div>
        <template #footer>
          <Button :label="$t('no')" icon="pi pi-times" text @click="removeDialogVisible = false" />
          <Button :label="$t('yes')" icon="pi pi-check" severity="danger" @click="confirmRemove" />
        </template>
      </Dialog>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick } from 'vue'
import { useTranslation } from 'i18next-vue'
import Toolbar from 'primevue/toolbar'
import Button from 'primevue/button'
import TreeTable from 'primevue/treetable'
import Column from 'primevue/column'
import Tag from 'primevue/tag'
import Popover from 'primevue/popover'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'

const { t } = useTranslation()

// --- Connector Popover ---
const connectorPopover = ref()
const selectedConnectors = ref([])

const activeConnectors = computed(() =>
  selectedConnectors.value.map(c => ({
    key: c,
    label: c,
    icon: connectorIcon(c),
    command: () => console.log(`Clicked connector: ${c}`)
  }))
)

const openConnectorMenu = async (event, connectors) => {
  selectedConnectors.value = connectors
  worktreePopover.value.hide()
  connectorPopover.value.hide()
  await nextTick()
  connectorPopover.value.show(event)
}

// --- Worktree Popover ---
const worktreePopover = ref()
const selectedWorktree = ref(null)
const selectedWorktreeNode = ref(null)

const activeWorktreeItems = computed(() => {
  const node = selectedWorktreeNode.value
  if (!node) return []
  return [
    node.data.status === 'active'
      ? {
          key: 'rsync',
          label: t('rsync'),
          icon: 'pi pi-refresh',
          command: () => {
            console.log(`Rsync worktree: ${node.data.name}`)
          }
        }
      : {
          key: 'activate',
          label: t('activate'),
          icon: 'pi pi-play',
          command: () => {
            node.data.status = 'active'
            console.log(`Activated worktree: ${node.data.name}`)
          }
        },
    {
      key: 'clone',
      label: t('clone'),
      icon: 'pi pi-copy',
      command: () => {
        cloneName.value = `${node.data.name}_clone`
        cloneDialogVisible.value = true
      }
    },
    { key: 'sep', separator: true },
    {
      key: 'rename',
      label: t('rename'),
      icon: 'pi pi-pencil',
      command: () => {
        newName.value = node.data.name
        renameDialogVisible.value = true
      }
    },
    {
      key: 'remove',
      label: t('remove'),
      icon: 'pi pi-trash',
      danger: true,
      command: () => {
        removeDialogVisible.value = true
      }
    }
  ]
})

const openWorktreeMenu = async (event, node) => {
  selectedWorktreeNode.value = node
  selectedWorktree.value = node.data
  connectorPopover.value.hide()
  worktreePopover.value.hide()
  await nextTick()
  worktreePopover.value.show(event)
}

// --- Dialogs ---
const cloneDialogVisible = ref(false)
const renameDialogVisible = ref(false)
const removeDialogVisible = ref(false)
const newName = ref('')
const cloneName = ref('')

const confirmClone = () => {
  console.log(`Cloned worktree ${selectedWorktree.value.name} as ${cloneName.value}`)
  cloneDialogVisible.value = false
}

const confirmRename = () => {
  console.log(`Renamed worktree from ${selectedWorktree.value.name} to ${newName.value}`)
  selectedWorktree.value.name = newName.value
  renameDialogVisible.value = false
}

const confirmRemove = () => {
  console.log(`Removed worktree ${selectedWorktree.value.name}`)
  removeDialogVisible.value = false
}

// --- Helpers ---
const connectorIcon = (c) => {
  const icons = {
    telegram: 'pi pi-telegram',
    discord: 'pi pi-discord',
    slack: 'pi pi-slack',
    whatsapp: 'pi pi-whatsapp',
  }
  return icons[c] || 'pi pi-link'
}

const statusSeverity = (s) => {
  const severities = {
    running: 'success',
    stopped: 'secondary',
    active: 'success',
    ready: 'secondary',
  }
  return severities[s] || 'secondary'
}

const nodes = ref([
  {
    key: '0',
    data: { type: 'sandbox', name: 'A', status: 'running', created_at: '2025-03-15 10:00', connectors: ['telegram', 'discord'] },
    icon: 'pi pi-fw pi-server',
    children: [
      { key: '0-0', data: { type: 'worktree', name: 'state0', status: 'active', created_at: '2025-03-15 10:00' }, icon: 'pi pi-fw pi-database' },
      { key: '0-1', data: { type: 'worktree', name: 'state1', status: 'ready', created_at: '2025-03-20 14:30' }, icon: 'pi pi-fw pi-camera' },
      { key: '0-2', data: { type: 'worktree', name: 'state2', status: 'ready', created_at: '2025-03-25 09:15' }, icon: 'pi pi-fw pi-camera' }
    ]
  },
  {
    key: '1',
    data: { type: 'sandbox', name: 'B', status: 'stopped', created_at: '2025-03-10 08:30', connectors: ['slack'] },
    icon: 'pi pi-fw pi-server',
    children: [
      { key: '1-0', data: { type: 'worktree', name: 'state0', status: 'active', created_at: '2025-03-10 08:30' }, icon: 'pi pi-fw pi-database' }
    ]
  }
])

const createSandbox = () => {
  console.log("Create sandbox clicked")
}
</script>

<style scoped>
.sandbox-view {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.sandbox-toolbar {
  border-radius: 0.5rem;
}

.tree-container {
  width: 100%;
}

.w-full {
  width: 100%;
}

.mr-2 {
  margin-right: 0.5rem;
}

.text-muted {
  color: var(--p-text-muted-color);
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

.popover-menu-item:hover:not(.disabled) {
  background: var(--p-surface-100);
}

.p-dark .popover-menu-item:hover:not(.disabled) {
  background: var(--p-surface-700);
}

.popover-menu-item.disabled {
  opacity: 0.4;
  cursor: default;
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
</style>
