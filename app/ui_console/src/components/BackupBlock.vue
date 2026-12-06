<template>
  <div class="flex flex-col gap-2">
    <div class="flex items-center gap-2">
      <strong v-if="latestCompletedTime !== null">
        {{ $t('backed_up') }}
      </strong>
      <span
        style="margin-left: auto;"
        v-tooltip.top="backupBusy ? $t('backup_in_progress') : null"
      >
        <Button
          icon="pi pi-refresh" loadingIcon="pi pi-refresh pi-spin"
          severity="secondary" text rounded size="small"
          :aria-label="$t('refresh')"
          :loading="loadingStatus || backupBusy"
          @click="loadStatus"
        />
      </span>
    </div>
    <div>
      <span v-if="!loaded">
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
          <span class="backup-time">{{ getStorageStatusText() }}</span>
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
      v-if="storageStatus?.quota_exceeded"
      severity="warn" size="small" icon="pi pi-exclamation-triangle"
    >
      {{ $t('backup_quota_exceeded') }}
    </Message>
    <Message v-if="error" severity="error" size="small" icon="pi pi-times-circle">
      {{ $t(error) }}
    </Message>
    <Message
      v-if="kind === 'browser' && triggering"
      severity="info" size="small" icon="pi pi-info-circle"
    >
      {{ $t('browser_backup_patience_note') }}
    </Message>
    <slot
      :trigger-backup="triggerBackup"
      :triggering="triggering"
      :backup-busy="backupBusy"
      :can-proceed="loaded && !backupBusy"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import axios from 'axios'
import dayjs from 'dayjs'
import { useTranslation } from 'i18next-vue'
import Button from 'primevue/button'
import Message from 'primevue/message'
import Tooltip from 'primevue/tooltip'
import { useToast } from 'primevue/usetoast'

const vTooltip = Tooltip

const props = defineProps({
  hostUrl: { type: String, required: true },
  kind: { type: String, required: true },
  fileBrowserUrl: { type: String, required: true }
})
const emit = defineEmits(['latest'])

const { t, i18next } = useTranslation()
const toast = useToast()
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const backups = ref([])
const storageStatus = ref(null)
const loadingStatus = ref(false)
const profileBackupRunning = ref(false)
const loaded = ref(false)
const triggering = ref(false)
const error = ref('')
const currentTime = ref(Date.now())

const controller = new AbortController()
const requestConfig = { withCredentials: true, signal: controller.signal }
let waitTimer
let statusTimer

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

const latestCompletedTime = computed(() => {
  // Only a completed backup counts; a started-but-unfinished run is not restorable.
  const stamp = props.kind === 'jfs'
    ? storageStatus.value?.end_time
    : backups.value[0]?.timestamp
  const time = stamp ? Date.parse(stamp) : NaN
  return error.value || Number.isNaN(time) ? null : time
})

watch(latestCompletedTime, time => emit('latest', time), { immediate: true })

const isStorageBackupUnfinished = ({ start_time: start, end_time: end }) => (
  Boolean(start) && (!end || dayjs(start).isAfter(end))
)

// A run skipped for quota also stays unfinished.
const storageBackupRunning = computed(() => (
  storageStatus.value !== null &&
  !storageStatus.value.quota_exceeded && isStorageBackupUnfinished(storageStatus.value)
))

const backupBusy = computed(() => (
  triggering.value || storageBackupRunning.value || profileBackupRunning.value
))

const formatTimeAgo = date => {
  // Accessing the current language refreshes relative time when the locale changes.
  const _lang = i18next.language
  return dayjs(date).from(currentTime.value)
}

const getStorageStatusText = () => {
  const { start_time: start, end_time: end } = storageStatus.value
  if (isStorageBackupUnfinished(storageStatus.value)) {
    return t('backup_started_at', { time: formatTimeAgo(start) })
  } else {
    return t('backup_finished_at', { time: formatTimeAgo(end) })
  }
}

const backupUrl = name => {
  const url = new URL(props.fileBrowserUrl)
  if (props.kind === 'jfs') {
    url.searchParams.set('location', 'bkup')
    url.searchParams.set('context', 'readonly')
  } else {
    url.pathname += encodeURIComponent(name)
  }
  return url.toString()
}

const showError = (cause, key) => {
  if (!controller.signal.aborted) {
    console.error('Backup request failed:', cause)
    error.value = key
  }
}

// Every status load queues the next one; "New Backup" restarts the countdown.
const scheduleNextPoll = () => {
  clearTimeout(statusTimer)
  if (!isLayoutDebug && !controller.signal.aborted) {
    statusTimer = setTimeout(loadStatus, 5000)
  }
}

const loadStatus = async () => {
  clearTimeout(statusTimer)
  loadingStatus.value = true
  try {
    if (isLayoutDebug) {
      await new Promise(resolve => {
        waitTimer = setTimeout(resolve, 800)
      })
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
      const { data, status } = await axios.get(`${props.hostUrl}/mgr/api/v1/backups`, {
        ...requestConfig, params: { kind: props.kind, recent_k: 3 }
      })
      backups.value = data
      profileBackupRunning.value = (status === 202)
    }
    currentTime.value = Date.now()
    error.value = ''
  } catch (cause) {
    // A failed status request must not leave stale backups on screen.
    backups.value = []
    profileBackupRunning.value = false
    storageStatus.value = null
    showError(cause, 'err_fetch_backup')
  } finally {
    loadingStatus.value = false
    loaded.value = true
    scheduleNextPoll()
  }
}

const triggerBackup = async () => {
  triggering.value = true
  error.value = ''
  try {
    if (isLayoutDebug) {
      await new Promise(resolve => {
        waitTimer = setTimeout(resolve, 2000)
      })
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
      currentTime.value = Date.now()
    } else if (props.kind === 'jfs') {
      await axios.post(`${props.hostUrl}/backup/api/v1/trigger`, {}, requestConfig)
      // Optimistic until the next status load.
      storageStatus.value = {
        ...storageStatus.value, start_time: dayjs().toISOString(), quota_exceeded: false
      }
      scheduleNextPoll()
    } else {
      const { status } = await axios.put(
        `${props.hostUrl}/mgr/api/v1/${props.kind}/backup`, {}, {
          ...requestConfig,
          // 202: this backup is still running. 409: a previous backup of this
          // kind is still running.
          validateStatus: status => (status >= 200 && status < 300) || status === 409
        }
      )
      if (status === 202 || status === 409) {
        profileBackupRunning.value = true
        toast.add({
          severity: 'info', summary: t('info'), detail: t('backup_still_running'), life: 5000
        })
        scheduleNextPoll()
        return
      }
      await loadStatus()
    }
    toast.add({
      severity: 'success', summary: t('success'),
      detail: t(props.kind === 'jfs' ? 'success_trigger_backup' : 'success_backup'),
      life: 3000
    })
  } catch (cause) {
    showError(cause, 'err_trigger_backup')
  } finally {
    triggering.value = false
  }
}

onMounted(loadStatus)

onUnmounted(() => {
  controller.abort()
  clearTimeout(waitTimer)
  clearTimeout(statusTimer)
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
