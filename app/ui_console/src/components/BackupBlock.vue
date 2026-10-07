<template>
  <div class="flex flex-col gap-2">
    <strong v-if="!error && (backups.length || storageStatus?.start_time || storageStatus?.end_time)">
      {{ $t('backed_up') }}
    </strong>
    <div>
      <span v-if="fetching && !backups.length && !storageStatus">
        {{ $t('status_reloading') }}
      </span>
      <ul v-else-if="backups.length || storageStatus?.start_time || storageStatus?.end_time" class="backup-list">
        <li v-for="backup in backups" :key="backup.name">
          <span class="backup-time">{{ formatTimeAgo(backup.timestamp) }}</span>
          <a
            :href="backupUrl(backup.name)"
            :title="new Date(backup.timestamp).toLocaleString(i18next.language)"
            class="backup-link text-primary-500 hover:underline"
            target="_blank" rel="noopener noreferrer"
          >{{ backup.name }}</a>
        </li>
        <li v-if="storageStatus?.start_time || storageStatus?.end_time">
          <span class="backup-time">{{ getBackupTimeText() }}</span>
          <a
            :href="backupUrl()"
            class="backup-link text-primary-500 hover:underline"
            target="_blank" rel="noopener noreferrer"
          >{{ $t('view_backed_up_worktrees') }}</a>
        </li>
      </ul>
      <Message
        v-else-if="!error"
        severity="warn" size="small" icon="pi pi-exclamation-triangle"
      >
        {{ $t('no_backups') }}
      </Message>
    </div>
    <Message
      v-if="showSnapshotNotice"
      severity="warn" size="small" icon="pi pi-exclamation-triangle"
    >
      {{ $t('jfs_snapshot_notice', { file_backup: $t('orphan_storage') }) }}
    </Message>
    <Message v-if="error" severity="error" size="small" icon="pi pi-times-circle">
      {{ $t(error) }}
    </Message>
    <slot
      :trigger-backup="triggerBackup"
      :loading="busy"
      :disabled="disabled || fetching || busy"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import axios from 'axios'
import dayjs from 'dayjs'
import { useTranslation } from 'i18next-vue'
import Message from 'primevue/message'
import { useToast } from 'primevue/usetoast'

const props = defineProps({
  hostUrl: { type: String, required: true },
  kind: { type: String, required: true },
  fileBrowserUrl: { type: String, required: true },
  priorLatest: { type: Array, default: () => [] },
  disabled: Boolean
})
const emit = defineEmits(['busy', 'latest'])

const { t, i18next } = useTranslation()
const toast = useToast()
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const backups = ref([])
const storageStatus = ref(null)
const fetching = ref(false)
const busy = ref(false)
const error = ref('')
const snapshotTime = ref(Date.now())

const controller = new AbortController()
const requestConfig = { withCredentials: true, signal: controller.signal }
let waitTimer

const mockBackups = [
  {
    name: `${props.kind}-profile.bkup.20261006-120000.zip`,
    timestamp: dayjs().subtract(3, 'minute').toISOString()
  },
  {
    name: `${props.kind}-profile.bkup.20261006-113000.zip`,
    timestamp: dayjs().subtract(30, 'minute').toISOString()
  },
  {
    name: `${props.kind}-profile.bkup.20261003-120000.zip`,
    timestamp: dayjs().subtract(3, 'day').toISOString()
  }
]

const mockStorageStatus = {
  start_time: dayjs().subtract(31, 'minute').toISOString(),
  end_time: dayjs().subtract(30, 'minute').toISOString(),
  quota_exceeded: false
}

watch(busy, value => emit('busy', value))

const latestTime = computed(() => {
  // Only a completed backup counts; a started-but-unfinished run is not restorable.
  const stamp = props.kind === 'jfs'
    ? storageStatus.value?.end_time
    : backups.value[0]?.timestamp
  const time = stamp ? Date.parse(stamp) : NaN
  return Number.isNaN(time) ? null : time
})

watch([latestTime, error], ([time, err]) => emit('latest', err ? null : time), { immediate: true })

const showSnapshotNotice = computed(() => {
  if (props.kind !== 'jfs' || error.value || latestTime.value === null) return false
  const priorMax = Math.max(...props.priorLatest.map(time => time ?? -Infinity), -Infinity)
  return latestTime.value > priorMax
})

const formatTimeAgo = date => {
  // Accessing the current language refreshes relative time when the locale changes.
  const _lang = i18next.language
  return dayjs(date).from(snapshotTime.value)
}

const getBackupTimeText = () => {
  const { start_time: start, end_time: end } = storageStatus.value
  if (start && (!end || dayjs(start).isAfter(end))) {
    return t('backup_started_at', { time: formatTimeAgo(start) })
  } else {
    return t('backup_finished_at', { time: formatTimeAgo(end) })
  }
}

const backupUrl = name => {
  const url = new URL(props.fileBrowserUrl)
  if (props.kind === 'jfs') {
    url.searchParams.set('location', 'bkup')
  } else {
    url.pathname += encodeURIComponent(name)
  }
  return url.toString()
}

const wait = ms => new Promise(resolve => {
  waitTimer = setTimeout(resolve, ms)
})

const showError = (cause, key) => {
  if (!controller.signal.aborted) {
    console.error('Backup request failed:', cause)
    error.value = key
  }
}

const loadStatus = async () => {
  fetching.value = true
  error.value = ''
  try {
    if (isLayoutDebug) {
      await wait(800)
      if (Math.random() < 0.2) throw new Error('Mock backup status request failed')
      if (props.kind === 'jfs') {
        storageStatus.value = Math.random() < 0.3
          ? { start_time: null, end_time: null, quota_exceeded: false }
          : mockStorageStatus
      } else {
        backups.value = Math.random() < 0.3 ? [] : mockBackups
      }
    } else if (props.kind === 'jfs') {
      const { data } = await axios.get(
        `${props.hostUrl}/backup/api/v1/last_time`, requestConfig
      )
      storageStatus.value = data
    } else {
      const { data } = await axios.get(`${props.hostUrl}/mgr/api/v1/backups`, {
        ...requestConfig, params: { kind: props.kind, recent_k: 3 }
      })
      backups.value = data
    }
    snapshotTime.value = Date.now()
  } catch (cause) {
    // A failed status request must not leave stale backups on screen.
    backups.value = []
    storageStatus.value = null
    showError(cause, 'err_fetch_backup')
  } finally {
    fetching.value = false
  }
}

const triggerStorageBackup = async () => {
  const statusUrl = `${props.hostUrl}/backup/api/v1/last_time`
  const { data: previous } = await axios.get(statusUrl, requestConfig)
  await axios.post(`${props.hostUrl}/backup/api/v1/trigger`, {}, requestConfig)
  toast.add({
    severity: 'success', summary: t('success'),
    detail: t('success_trigger_backup'), life: 3000
  })
  let status
  let waitingForStart
  let running
  do {
    await wait(2000)
    const { data } = await axios.get(statusUrl, requestConfig)
    status = data

    waitingForStart = status.start_time === previous.start_time
    running = !status.quota_exceeded && (
      !status.end_time || dayjs(status.end_time).isBefore(status.start_time)
    )
  } while (waitingForStart || running)
  storageStatus.value = status
  snapshotTime.value = Date.now()
}

const triggerBackup = async () => {
  busy.value = true
  error.value = ''
  try {
    if (isLayoutDebug) {
      await wait(2000)
      const outcome = Math.random()
      if (outcome < 0.2) {
        throw new Error('Mock backup request failed')
      } else if (props.kind === 'jfs') {
        storageStatus.value = {
          start_time: dayjs().toISOString(),
          end_time: outcome < 0.4 ? mockStorageStatus.end_time : dayjs().toISOString(),
          quota_exceeded: outcome < 0.4
        }
      } else {
        backups.value = [
          {
            name: `${props.kind}-profile.bkup.20261006-130000.zip`,
            timestamp: dayjs().toISOString()
          },
          ...mockBackups.slice(0, 2)
        ]
      }
      snapshotTime.value = Date.now()
    } else if (props.kind === 'jfs') {
      await triggerStorageBackup()
    } else {
      await axios.put(`${props.hostUrl}/mgr/api/v1/${props.kind}/backup`, {}, requestConfig)
      await loadStatus()
    }
    if (!storageStatus.value?.quota_exceeded) {
      toast.add({
        severity: 'success', summary: t('success'),
        detail: t('success_backup'), life: 3000
      })
    } else {
      toast.add({
        severity: 'error', summary: t('error'),
        detail: t('backup_quota_exceeded'), life: 5000
      })
    }
  } catch (cause) {
    showError(cause, 'err_trigger_backup')
  } finally {
    busy.value = false
  }
}

onMounted(loadStatus)

onUnmounted(() => {
  controller.abort()
  clearTimeout(waitTimer)
  emit('busy', false)
})
</script>

<style scoped>
.backup-list {
  list-style: none;
  margin: 0.25rem 0 0;
  padding: 0;
}

.backup-list li + li {
  margin-top: 0.25rem;
}

.backup-list li {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 1rem;
}

.backup-time {
  flex-shrink: 0;
}

.backup-list .backup-link {
  min-width: 0;
  text-align: right;
}

.backup-link {
  overflow-wrap: anywhere;
}

</style>
