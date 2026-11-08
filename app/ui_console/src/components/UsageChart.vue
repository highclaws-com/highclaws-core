<template>
  <div class="chart-scroll">
    <section class="chart">
      <div v-if="!timestamps.length" class="empty">{{ $t('no_data') }}</div>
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
  memoryPoints: { type: Array, default: () => [] },
  memoryBytesPoints: { type: Array, default: () => [] },
  cpuCores: { type: Number, default: null },
  memoryTotalBytes: { type: Number, default: null }
})

const PLOT_HEIGHT = 300
const GIB = 1024 ** 3

const plotElement = ref()
let plot = null
let resizeObserver = null

// Sorted timestamps of all series together,
// e.g. CPU [t2, t3] + RAM [t1, t2] -> [t1, t2, t3].
const timestamps = computed(() => {
  const allPoints = [
    ...props.cpuPoints,
    ...props.memoryPoints,
    ...props.memoryBytesPoints
  ]
  const unique = new Set(allPoints.map(point => point.timestamp))
  return [...unique].sort((a, b) => a - b)
})

// One series' values placed on the shared timestamps, null where it has
// no point, e.g. CPU [t2: 28, t3: 30] on [t1, t2, t3] -> [null, 28, 30].
const align = points => {
  const valueByTimestamp = new Map(
    points.map(point => [point.timestamp, point.value])
  )
  return timestamps.value.map(
    timestamp => valueByTimestamp.get(timestamp) ?? null
  )
}

// Hovered percent, e.g. 28.04 -> "28.0%"; no point -> "-".
const percentLabel = value => {
  if (value == null) {
    return '-'
  } else {
    return `${value.toFixed(1)}%`
  }
}

// Hovered RAM, e.g. 54.0 and 5218762752 bytes -> "54.0% (4.86 GiB)".
// Bytes come from a separate query and can miss the newest point,
// e.g. 54.0 with no bytes -> "54.0%".
const memoryLabel = (value, bytes) => {
  if (value == null || bytes == null) {
    return percentLabel(value)
  } else {
    return `${percentLabel(value)} (${(bytes / GIB).toFixed(2)} GiB)`
  }
}

const themeColors = () => {
  const dark = document.documentElement.classList.contains('p-dark')
  return {
    text: dark ? '#d1d5db' : '#4b5563',
    grid: dark ? '#4b5563' : '#d1d5db',
    cpu: dark ? '#60a5fa' : '#2563eb',
    memory: dark ? '#fb923c' : '#ea580c'
  }
}

const plotOptions = (width, memoryBytes) => {
  const colors = themeColors()
  const grid = { show: true, stroke: colors.grid, dash: [4, 4] }
  return {
    width,
    height: PLOT_HEIGHT,
    cursor: { show: true },
    legend: { show: true },
    scales: { y: { range: [0, 100] } },
    axes: [
      {
        stroke: colors.text,
        border: { show: false },
        rotate: -45,
        size: 72,
        grid
      },
      {
        stroke: colors.text,
        border: { show: false },
        values: (_u, values) => values.map(value => `${value}%`),
        grid
      }
    ],
    series: [
      {},
      {
        label: 'CPU',
        stroke: colors.cpu,
        width: 2,
        points: { show: false },
        // uPlot passes index null when no point is hovered; then show the
        // capacity, e.g. "2 vCPU".
        value: (_u, value, _seriesIndex, index) => {
          if (index != null) {
            return percentLabel(value)
          } else if (props.cpuCores != null) {
            return `${props.cpuCores} vCPU`
          } else {
            return '-'
          }
        }
      },
      {
        label: 'RAM',
        stroke: colors.memory,
        width: 2,
        points: { show: false },
        value: (_u, value, _seriesIndex, index) => {
          if (index != null) {
            return memoryLabel(value, memoryBytes[index])
          } else if (props.memoryTotalBytes != null) {
            return `${(props.memoryTotalBytes / GIB).toFixed(2)} GiB`
          } else {
            return '-'
          }
        }
      }
    ]
  }
}

const clear = () => {
  resizeObserver?.disconnect()
  resizeObserver = null
  plot?.destroy()
  plot = null
}

const draw = async () => {
  // Wait for the plot element first, then clear and create with no await
  // in between, so a data change and a theme change arriving together
  // still leave one plot.
  await nextTick()
  clear()
  if (!timestamps.value.length) return

  const element = plotElement.value
  const options = plotOptions(
    element.clientWidth,
    align(props.memoryBytesPoints)
  )
  const data = [
    timestamps.value,
    align(props.cpuPoints),
    align(props.memoryPoints)
  ]
  plot = new uPlot(options, data, element)

  resizeObserver = new ResizeObserver(([entry]) => {
    plot?.setSize({ width: entry.contentRect.width, height: PLOT_HEIGHT })
  })
  resizeObserver.observe(element)
}

watch(
  () => [props.cpuPoints, props.memoryPoints, props.memoryBytesPoints],
  draw,
  { immediate: true }
)

// Redraw with the new colors when the light/dark class on <html> changes.
const themeObserver = new MutationObserver(draw)
themeObserver.observe(document.documentElement, {
  attributes: true,
  attributeFilter: ['class']
})

onBeforeUnmount(() => {
  themeObserver.disconnect()
  clear()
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
  color: var(--p-gray-600);
  width: 100%;
}

:deep(.u-cursor-x),
:deep(.u-cursor-y) {
  border-color: var(--p-gray-600);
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
  color: var(--p-gray-300);
}

:global(.p-dark) :deep(.u-cursor-x),
:global(.p-dark) :deep(.u-cursor-y) {
  border-color: var(--p-gray-300);
}
</style>
