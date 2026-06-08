<template>
  <div class="jr">
    <template v-if="isPlainObject(value)">
      <div v-for="key in Object.keys(value)" :key="key" class="jr-field">
        <span class="jr-key">{{ key }}</span>
        <EventJsonRenderer v-if="isNested(value[key])" :value="value[key]" />
        <pre v-else>{{ formatScalar(value[key]) }}</pre>
      </div>
    </template>
    <template v-else-if="Array.isArray(value)">
      <div v-for="(item, index) in value" :key="index" class="jr-field">
        <span class="jr-key">[{{ index }}]</span>
        <EventJsonRenderer v-if="isNested(item)" :value="item" />
        <pre v-else>{{ formatScalar(item) }}</pre>
      </div>
    </template>
    <template v-else>
      <pre>{{ formatScalar(value) }}</pre>
    </template>
  </div>
</template>

<script setup>
defineProps({
  value: { default: null },
})

const isPlainObject = (value) => value !== null && typeof value === 'object' && !Array.isArray(value)
const isNested = (value) => value !== null && typeof value === 'object'

const formatScalar = (value) => {
  if (typeof value === 'string') return value
  return JSON.stringify(value, null, 2)
}
</script>

<style scoped>
.jr {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.jr-field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.jr-key {
  color: var(--p-text-muted-color);
  font-size: 0.8125rem;
  font-weight: 700;
}

pre {
  max-width: 100%;
  margin: 0;
  overflow-wrap: break-word;
  word-break: break-word;
  white-space: pre-wrap;
  border-radius: 0.5rem;
  border: 1px solid var(--p-content-border-color);
  background: var(--p-content-background);
  color: var(--p-text-muted-color);
  padding: 0.5rem;
  font-size: 0.8125rem;
  line-height: 1.5;
}
</style>
