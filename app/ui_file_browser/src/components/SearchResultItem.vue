<template>
  <div>
    <div class="flex flex-col mb-1 gap-1">
      <div v-for="item in result.paths.slice(0, 2)" :key="item.path" class="flex items-center justify-between min-w-0">
        <span class="block font-medium truncate hover:underline result-path">
          {{ item.path }}
        </span>
        <div v-if="item.tags?.length" class="flex gap-1.5 ml-3 shrink-0 items-center">
          <div
            v-for="rawTag in item.tags"
            :key="rawTag"
            class="px-2 py-0.5 text-xs rounded font-bold"
            :class="formatTagDisplay(rawTag).colorClass"
          >
            {{ formatTagDisplay(rawTag).text }}
          </div>
        </div>
      </div>
      <span v-if="result.paths.length > 2" class="block font-medium truncate muted-text">
        ...
      </span>
    </div>
    <span v-if="result.snippet" class="text-xs mt-1 italic line-clamp-4 muted-text" v-html="result.snippet" />
  </div>
</template>

<script setup>
import { formatTagDisplay } from './searchTagDisplay'

defineProps({
  result: { type: Object, required: true },
})
</script>

<style scoped>
.result-path {
  color: var(--p-primary-color);
}

.muted-text {
  color: var(--p-text-muted-color);
}
</style>
