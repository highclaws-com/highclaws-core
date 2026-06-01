<template>
  <div class="jr">
    <template v-if="isObject">
      <div class="jr-field" v-for="key in Object.keys(value)" :key="key">
        <span class="jr-key">{{ key }}:</span>
        <pre>{{ value[key] }}</pre>
      </div>
    </template>
    <template v-else>
      <pre>{{ value }}</pre>
    </template>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  value: { default: null },
  depth: { type: Number, default: 0 },
  collapsed: { type: Boolean, default: false }
})

const isObject = computed(() => {
  return props.value !== null
    && typeof props.value === 'object'
    && !Array.isArray(props.value)
})
</script>
