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
        <Column field="connectors" :header="$t('connectors')" style="min-width: 150px">
          <template #body="slotProps">
            <span v-if="slotProps.node.data.connectors">
              <i v-for="c in slotProps.node.data.connectors" :key="c" :class="connectorIcon(c)" class="mr-2" />
            </span>
            <span v-else class="text-muted">-</span>
          </template>
        </Column>
      </TreeTable>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useTranslation } from 'i18next-vue'
import Toolbar from 'primevue/toolbar'
import Button from 'primevue/button'
import TreeTable from 'primevue/treetable'
import Column from 'primevue/column'
import Tag from 'primevue/tag'

const { t } = useTranslation()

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
    active: 'info',
    ready: 'success',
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
</style>
