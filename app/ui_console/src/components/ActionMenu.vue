<template>
  <TieredMenu
    ref="menu"
    :model="normalizedModel"
    :popup="true"
    :pt="{ root: { class: 'action-menu' } }"
  >
    <template #itemicon="slotProps">
      <OverlayBadge
        v-if="slotProps.item.todo"
        :value="slotProps.item.todo === true ? '' : badgeCapped(slotProps.item.todo, 10)"
        severity="danger"
        :class="['action-todo-badge', { 'action-count-badge': slotProps.item.todo !== true }]"
      >
        <i :class="[slotProps.class, slotProps.item.icon]" />
      </OverlayBadge>
      <i v-else-if="slotProps.item.icon" :class="[slotProps.class, slotProps.item.icon]" />
    </template>
  </TieredMenu>
</template>

<script setup>
import { computed, ref } from 'vue'
import TieredMenu from 'primevue/tieredmenu'
import OverlayBadge from 'primevue/overlaybadge'

const props = defineProps({
  model: { type: Array, default: () => [] }
})

const menu = ref()

const normalizeItem = (item) => {
  if (item.separator) return item
  const normalized = {
    ...item,
    ...(item.danger ? { class: [item.class, 'action-danger'] } : {}),
    ...(item.items ? { items: item.items.map(normalizeItem) } : {})
  }
  if (normalized.disabled === true) normalized.command = undefined
  return normalized
}

const normalizedModel = computed(() => props.model.map(normalizeItem))

const badgeCapped = (count, cap) => count > cap ? `${cap}+` : count

defineExpose({
  show: (event, target) => {
    menu.value.target = target
    menu.value.show(event)
  },
  hide: () => menu.value.hide()
})
</script>

<style>
.action-menu :where(.p-tieredmenu-item.action-danger) > .p-tieredmenu-item-content,
.action-menu :where(.p-tieredmenu-item.action-danger) > .p-tieredmenu-item-content .p-tieredmenu-item-icon {
  color: var(--p-red-500);
}

.action-menu .p-tieredmenu-item.p-disabled {
  opacity: 0.5;
  pointer-events: none;
}

.action-menu .action-count-badge > .p-badge {
  font-size: 0.6rem !important;
  height: 0.9rem !important;
  line-height: 0.9rem !important;
  min-width: 0.9rem !important;
  padding: 0 0.1875rem !important;
}
</style>
