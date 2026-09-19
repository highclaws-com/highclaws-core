<template>
  <Menu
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
      <i v-else :class="[slotProps.class, slotProps.item.icon]" />
    </template>
  </Menu>
</template>

<script setup>
import { computed, ref } from 'vue'
import Menu from 'primevue/menu'
import OverlayBadge from 'primevue/overlaybadge'

const props = defineProps({
  model: { type: Array, default: () => [] }
})

const menu = ref()

const normalizedModel = computed(() =>
  props.model.map((item) =>
    item.danger && !item.separator
      ? { ...item, class: [item.class, 'action-danger'] }
      : item
  )
)

const badgeCapped = (count, cap) => count > cap ? `${cap}+` : count

defineExpose({
  show: (event, target) => menu.value.show(event, target),
  hide: () => menu.value.hide()
})
</script>

<style>
.action-menu .p-menu-item.action-danger .p-menu-item-content,
.action-menu .p-menu-item.action-danger .p-menu-item-icon {
  color: var(--p-red-500);
}

.action-menu .p-menu-item.p-disabled {
  opacity: 0.5;
}

.action-menu .p-menu-item.p-disabled .p-menu-item-link {
  cursor: default;
}

.action-menu .action-count-badge > .p-badge {
  font-size: 0.6rem !important;
  height: 0.9rem !important;
  line-height: 0.9rem !important;
  min-width: 0.9rem !important;
  padding: 0 0.1875rem !important;
}
</style>
