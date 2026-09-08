<template>
  <div class="chart-scroll">
    <section class="chart">
      <div v-if="!timestamps.length" class="empty">No data</div>
      <div v-else ref="plotElement" class="plot"></div>
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import uPlot from 'uplot'
import 'uplot/dist/uPlot.min.css'

const props = defineProps({
  cpuPoints: { type: Array, default: () => [] },
  memoryPoints: { type: Array, default: () => [] }
})

const plotElement = ref()
const timestamps = computed(() => props.cpuPoints.map(point => point.timestamp))
let plot
let resizeObserver
let themeObserver

const draw = async () => {
  plot?.destroy()
  plot = null
  resizeObserver?.disconnect()
  resizeObserver = null
  if (!timestamps.value.length) return

  await nextTick()
  const element = plotElement.value
  const dark = document.documentElement.classList.contains('p-dark')
  const textColor = dark ? '#d1d5db' : '#4b5563'
  const gridColor = dark ? '#4b5563' : '#d1d5db'
  const cpuColor = dark ? '#60a5fa' : '#2563eb'
  const memoryColor = dark ? '#fb923c' : '#ea580c'
  const options = {
    width: element.clientWidth,
    height: 300,
    cursor: { show: true },
    legend: { show: true },
    scales: { y: { range: [0, 100] } },
    axes: [
      {
        stroke: textColor,
        border: { show: false },
        rotate: -45,
        size: 72,
        grid: { show: true, stroke: gridColor, dash: [4, 4] }
      },
      {
        stroke: textColor,
        border: { show: false },
        values: (_u, values) => values.map(value => `${value}%`),
        grid: { show: true, stroke: gridColor, dash: [4, 4] }
      }
    ],
    series: [
      {},
      {
        label: 'CPU',
        stroke: cpuColor,
        width: 2,
        points: { show: false },
        value: (_u, value) => value == null ? '-' : `${value.toFixed(1)}%`
      },
      {
        label: 'RAM',
        stroke: memoryColor,
        width: 2,
        points: { show: false },
        value: (_u, value) => value == null ? '-' : `${value.toFixed(1)}%`
      }
    ]
  }
  plot = new uPlot(options, [
    timestamps.value,
    props.cpuPoints.map(point => point.value),
    props.memoryPoints.map(point => point.value)
  ], element)

  resizeObserver = new ResizeObserver(([entry]) => {
    plot?.setSize({ width: entry.contentRect.width, height: 300 })
  })
  resizeObserver.observe(element)
}

watch(
  () => [props.cpuPoints, props.memoryPoints],
  draw,
  { immediate: true }
)

themeObserver = new MutationObserver(draw)
themeObserver.observe(document.documentElement, {
  attributes: true,
  attributeFilter: ['class']
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  themeObserver?.disconnect()
  plot?.destroy()
})
</script>

<style scoped>
.chart-scroll {
  overflow-x: auto;
}

.chart {
  min-width: 30rem;
  padding: 1rem;
}

.plot {
  color: #4b5563;
  width: 100%;
}

:deep(.u-cursor-x),
:deep(.u-cursor-y) {
  border-color: #4b5563;
}

:deep(.u-legend .u-series:first-child) {
  display: none;
}

.empty {
  color: var(--p-text-color-secondary);
  font-size: 0.75rem;
  padding: 8rem 0;
  text-align: center;
}

:global(.p-dark) .plot {
  color: #d1d5db;
}

:global(.p-dark) :deep(.u-cursor-x),
:global(.p-dark) :deep(.u-cursor-y) {
  border-color: #d1d5db;
}
</style>
