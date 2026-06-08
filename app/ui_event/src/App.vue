<template>
  <div class="app-container">
    <Toast />
    <ConfirmDialog />

    <Toolbar class="header-glass">
      <template #start>
        <div class="title-block">
          <i class="pi pi-calendar" />
          <span class="toolbar-title">{{ t('app_title') }}</span>
        </div>
      </template>
      <template #end>
        <div class="actions-group">
          <Button :icon="isDark ? 'pi pi-sun' : 'pi pi-moon'" text rounded :aria-label="isDark ? t('light_mode') : t('dark_mode')" @click="toggleTheme" />
          <Button icon="pi pi-language" text rounded :aria-label="t('language')" @click="onLangClick" />
          <Menu ref="langMenu" :model="langItems" :popup="true" />
        </div>
      </template>
    </Toolbar>

    <main class="main-container">
      <section class="event-view">
        <Toolbar class="event-toolbar">
          <template #start>
            <div class="flex items-center gap-2 show-paused-control">
              <ToggleSwitch v-model="showPaused" @change="refreshCrons" />
              <label>{{ t('show_paused') }}</label>
            </div>
          </template>
          <template #end>
            <div class="flex gap-2">
              <Button :label="t('refresh')" icon="pi pi-refresh" severity="secondary" :loading="loading" @click="refreshAll" />
              <Button :label="t('mark_all_read')" icon="pi pi-check-circle" severity="primary" :disabled="!hasUnreadCrons" @click="markAllRead" />
            </div>
          </template>
        </Toolbar>

        <div class="table-container" v-if="sortedCrons.length">
          <DataTable :value="sortedCrons" class="cron-table" dataKey="id">
            <Column field="name" style="width: 40%; min-width: 320px">
              <template #header>
                <div class="sortable-header" @click="toggleSort('name')">
                  <i :class="sortIcon('name')" />
                  <span>{{ t('name') }}</span>
                </div>
              </template>
              <template #body="slotProps">
                <button class="cron-name cron-label" @click="openCron(slotProps.data)">
                  <OverlayBadge v-if="!slotProps.data.read" value="" severity="danger" class="unread-badge">
                    <i :class="['pi', scheduleIcon(slotProps.data), 'cron-icon', { watched: slotProps.data.watching }]" />
                  </OverlayBadge>
                  <i v-else :class="['pi', scheduleIcon(slotProps.data), 'cron-icon', { watched: slotProps.data.watching }]" />
                  <span class="cron-label-text">{{ slotProps.data.name || slotProps.data.id }}</span>
                </button>
              </template>
            </Column>

            <Column field="next_run_at" style="width: 20%; min-width: 180px">
              <template #header>
                <div class="sortable-header" @click="toggleSort('next_run_at')">
                  <i :class="sortIcon('next_run_at')" />
                  <span>{{ t('next_run') }}</span>
                </div>
              </template>
              <template #body="slotProps">
                <div>{{ nextRunText(slotProps.data) }}</div>
                <div class="cron-subtext">{{ scheduleText(slotProps.data) }}</div>
              </template>
            </Column>

            <Column field="created_at" style="width: 18%; min-width: 180px">
              <template #header>
                <div class="sortable-header" @click="toggleSort('created_at')">
                  <i :class="sortIcon('created_at')" />
                  <span>{{ t('created_at') }}</span>
                  <Button type="button" :icon="showDetailedCreatedTime ? 'pi pi-calendar' : 'pi pi-clock'" severity="secondary" text rounded class="time-toggle" @click.stop="showDetailedCreatedTime = !showDetailedCreatedTime" v-tooltip.top="t('toggle_time_format')" />
                </div>
              </template>
              <template #body="slotProps">
                {{ formatCreatedTime(slotProps.data.created_at) }}
              </template>
            </Column>

            <Column field="state" style="width: 12%; min-width: 120px">
              <template #header>
                <span class="column-title">{{ t('state') }}</span>
              </template>
              <template #body="slotProps">
                <Tag :value="stateText(slotProps.data.state)" :severity="stateSeverity(slotProps.data.state)" />
              </template>
            </Column>

            <Column style="width: 6.5rem; min-width: 6.5rem">
              <template #body="slotProps">
                <div class="action-buttons">
                  <Button type="button" :icon="slotProps.data.read ? 'pi pi-circle' : 'pi pi-check-circle'" severity="primary" text rounded v-tooltip.top="slotProps.data.read ? t('mark_unread') : t('mark_read')" :aria-label="slotProps.data.read ? t('mark_unread') : t('mark_read')" @click.stop="toggleRead(slotProps.data, { refreshMessages: false })" />
                  <Button type="button" icon="pi pi-ellipsis-v" severity="secondary" text rounded v-tooltip.top="t('more_actions')" :aria-label="t('more_actions')" @click="openActionMenu($event, slotProps.data)" />
                </div>
              </template>
            </Column>
          </DataTable>

          <Paginator
            v-if="pagination.totalItems > 5"
            :rows="pagination.limit"
            :totalRecords="pagination.totalItems"
            :first="pagination.page * pagination.limit"
            @page="(e) => { pagination.page = e.page; refreshCrons() }"
          />
        </div>

        <div v-else-if="!loading && !sortedCrons.length" class="placeholder-container">
          <i class="pi pi-clock placeholder-icon" />
          <span>{{ t('no_crons') }}</span>
        </div>

        <Popover ref="actionPopover">
          <div class="popover-menu">
            <template v-for="item in actionMenuItems" :key="item.key">
              <div v-if="item.separator" class="popover-separator" />
              <div
                v-else
                class="popover-menu-item"
                :class="{ danger: item.danger }"
                @click="item.command(); actionPopover.hide()"
              >
                <i :class="item.icon" />
                <span>{{ item.label }}</span>
              </div>
            </template>
          </div>
        </Popover>
      </section>
    </main>

    <Drawer v-model:visible="drawerVisible" position="right" class="event-drawer" :baseZIndex="2000" :style="{ width: 'min(100vw, 42rem)' }">
      <template #header>
        <div class="drawer-header">
          <span v-if="selectedCron" class="drawer-title cron-label">
            <i :class="['pi', scheduleIcon(selectedCron), 'cron-icon', { watched: selectedCron.watching }]" />
            <span class="cron-label-text">{{ selectedCron.name || selectedCron.id }}</span>
          </span>
          <span v-else class="drawer-title">{{ t('event_messages') }}</span>
        </div>
      </template>

      <section class="drawer-content">
        <Panel :header="selectedCron?.script ? t('script') : t('prompt')" class="trigger-panel">
          <pre>{{ selectedCron?.script || selectedCron?.prompt || t('empty_trigger') }}</pre>
        </Panel>

        <Message v-if="messageError" severity="error" icon="pi pi-exclamation-triangle" closable @close="messageError = ''">
          {{ messageError }}
        </Message>

        <article v-for="msg in selectedMessages" :key="msg.id" class="event-msg-card">
          <div class="msg-time">{{ formatTime(msg.created_at) }}</div>
          <div class="msg-type-row">
            <Tag :value="eventTypeText(msg.payload?.event_type)" severity="secondary" />
          </div>

          <template v-if="msg.payload?.event_type === 'job:thinking'">
            <div v-for="(entry, index) in msg.payload.context?.thinking_process || []" :key="index" class="chat-row">
              <i :class="['pi', thinkingRoleIcon(entry.role), 'thinking-role-icon']" />
              <div class="chat-stack">
                <div v-if="entry.content" class="message-bubble">{{ messageText(entry.content) }}</div>
                <Panel v-if="entry.reasoning" class="tool-bubble" toggleable collapsed>
                  <template #header>
                    <div class="tool-heading"><i class="pi pi-spinner-dotted" /> <span>{{ t('reasoning') }}</span></div>
                  </template>
                  <pre>{{ entry.reasoning }}</pre>
                </Panel>
                <Panel v-if="entry.tool_calls" class="tool-bubble" toggleable collapsed>
                  <template #header>
                    <div class="tool-heading"><i class="pi pi-wrench" /> <span>{{ t('tool_calls') }}</span></div>
                  </template>
                  <EventJsonRenderer :value="entry.tool_calls" />
                </Panel>
                <Panel v-if="extraEntryFields(entry)" class="tool-bubble" toggleable collapsed>
                  <template #header>
                    <div class="tool-heading"><i class="pi pi-code" /> <span>{{ t('metadata') }}</span></div>
                  </template>
                  <EventJsonRenderer :value="extraEntryFields(entry)" />
                </Panel>
              </div>
            </div>
          </template>

          <template v-else-if="msg.payload?.event_type === 'job:end'">
            <div v-if="msg.payload.context?.response" class="message-bubble">{{ messageText(msg.payload.context.response) }}</div>
            <Panel class="tool-bubble" toggleable collapsed>
              <template #header>
                <div class="tool-heading"><i class="pi pi-info-circle" /> <span>{{ t('run_context') }}</span></div>
              </template>
              <EventJsonRenderer :value="msg.payload.context" />
            </Panel>
          </template>

          <Panel v-else class="tool-bubble" toggleable collapsed>
            <template #header>
              <div class="tool-heading"><i class="pi pi-code" /> <span>{{ t('raw_json') }}</span></div>
            </template>
            <EventJsonRenderer :value="msg.payload" />
          </Panel>
        </article>

        <div v-if="selectedMessages.length === 0 && !messageLoading" class="empty-messages">{{ t('no_messages') }}</div>
      </section>
    </Drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { usePrimeVue } from 'primevue/config'
import { useTranslation } from 'i18next-vue'
import { useConfirm } from 'primevue/useconfirm'
import { useToast } from 'primevue/usetoast'
import cronstrue from 'cronstrue/i18n.js'
import dayjs from 'dayjs'
import duration from 'dayjs/plugin/duration'
import 'dayjs/locale/fr'
import 'dayjs/locale/ja'
import 'dayjs/locale/zh-cn'
import Button from 'primevue/button'
import Column from 'primevue/column'
import ConfirmDialog from 'primevue/confirmdialog'
import DataTable from 'primevue/datatable'
import Drawer from 'primevue/drawer'
import Menu from 'primevue/menu'
import Message from 'primevue/message'
import OverlayBadge from 'primevue/overlaybadge'
import Paginator from 'primevue/paginator'
import Panel from 'primevue/panel'
import Popover from 'primevue/popover'
import Tag from 'primevue/tag'
import Toast from 'primevue/toast'
import ToggleSwitch from 'primevue/toggleswitch'
import Toolbar from 'primevue/toolbar'
import EventJsonRenderer from './components/EventJsonRenderer.vue'

dayjs.extend(duration)

const { i18next, t } = useTranslation()
const primevue = usePrimeVue()
const confirm = useConfirm()
const toast = useToast()
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'

const showPaused = ref(false)
const showDetailedCreatedTime = ref(false)
const loading = ref(false)
const messageLoading = ref(false)
const messageError = ref('')
const crons = ref([])
const pagination = ref({
  page: 0,
  limit: 5,
  totalItems: 0,
  totalPages: 0,
})
const selectedCronId = ref(null)
const selectedMessages = ref([])
const drawerVisible = ref(false)
const sortField = ref('next_run_at')
const sortOrder = ref(1)
const actionPopover = ref()
const activeCron = ref(null)
const langMenu = ref()
const isDark = ref(false)
const currentLocale = ref(i18next.language || 'en')

const langItems = [
  { label: 'English', command: () => i18next.changeLanguage('en') },
  { label: '中文', command: () => i18next.changeLanguage('zh') },
  { label: 'Français', command: () => i18next.changeLanguage('fr') },
  { label: '日本語', command: () => i18next.changeLanguage('ja') },
]

const setDayjsLocale = (lng) => {
  if (lng?.toLowerCase().startsWith('zh')) dayjs.locale('zh-cn')
  else if (lng?.toLowerCase().startsWith('fr')) dayjs.locale('fr')
  else if (lng?.toLowerCase().startsWith('ja')) dayjs.locale('ja')
  else dayjs.locale('en')
}

const cronstrueLocale = (lng) => {
  if (lng?.toLowerCase().startsWith('zh')) return 'zh_CN'
  if (lng?.toLowerCase().startsWith('fr')) return 'fr'
  if (lng?.toLowerCase().startsWith('ja')) return 'ja'
  return 'en'
}

const spaceChineseCronText = (text) => text.replaceAll('在', '在 ').replaceAll('在  ', '在 ')

watch(() => i18next.language, () => {
  currentLocale.value = i18next.language || 'en'
  setDayjsLocale(currentLocale.value)

  if (i18next.exists('primevue', { returnObjects: true })) {
    const pvLocale = t('primevue', { returnObjects: true })
    if (pvLocale && typeof pvLocale === 'object') {
      primevue.config.locale = { ...primevue.config.locale, ...pvLocale, aria: { ...primevue.config.locale?.aria, ...pvLocale.aria } }
    }
  }
}, { immediate: true })

const apiBase = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '')

const selectedCron = computed(() => crons.value.find((cron) => cron.id === selectedCronId.value) || null)
const hasUnreadCrons = computed(() => crons.value.some((cron) => !cron.read))

const sortedCrons = computed(() => {
  if (!isLayoutDebug) return crons.value
  return [...crons.value].sort((a, b) => {
    const av = sortValue(a, sortField.value)
    const bv = sortValue(b, sortField.value)
    if (av < bv) return -1 * sortOrder.value
    if (av > bv) return 1 * sortOrder.value
    return 0
  })
})

const actionMenuItems = computed(() => {
  const cron = activeCron.value
  if (!cron) return []
  const isActive = cron.enabled && cron.state !== 'paused'
  return [
    {
      key: 'watch',
      label: cron.watching ? t('unwatch') : t('watch'),
      icon: cron.watching ? 'pi pi-eye-slash' : 'pi pi-eye',
      command: () => toggleWatch(cron),
    },
    {
      key: 'active',
      label: isActive ? t('pause') : t('activate'),
      icon: isActive ? 'pi pi-pause' : 'pi pi-play',
      command: () => toggleActive(cron),
    },
    { key: 'delete-separator', separator: true },
    {
      key: 'delete',
      label: t('delete'),
      icon: 'pi pi-trash',
      danger: true,
      command: () => confirmDelete(cron),
    },
  ]
})

const requestJson = async (path, options = {}) => {
  const response = await fetch(`${apiBase}${path}`, options)
  const data = await response.json()
  if (!response.ok) throw new Error(data.detail || data.error || response.statusText)
  return data
}

const mockCrons = () => [
  {
    id: 'd174d62c7936',
    name: 'google-news-first-headline',
    prompt: '',
    script: 'google_news_first_headline.py',
    no_agent: true,
    schedule: { kind: 'interval', minutes: 1, display: 'every 1m' },
    schedule_display: 'every 1m',
    enabled: true,
    state: 'scheduled',
    created_at: dayjs().subtract(2, 'hour').toISOString(),
    next_run_at: dayjs().add(42, 'second').toISOString(),
    read: false,
    watching: true,
  },
  {
    id: 'f10aed8ce057',
    name: 'Every 2 minutes: Chinese poem',
    prompt: 'Write a short Chinese poem in a random current mood. Output only the poem.',
    script: null,
    no_agent: false,
    schedule: { kind: 'interval', minutes: 2, display: 'every 2m' },
    schedule_display: 'every 2m',
    enabled: false,
    state: 'paused',
    created_at: dayjs().subtract(1, 'day').toISOString(),
    next_run_at: dayjs().subtract(3, 'hour').toISOString(),
    read: true,
    watching: true,
  },
  {
    id: 'eb9fb58767c2',
    name: 'Daily status digest',
    prompt: 'Summarize any important changes since the last run. If nothing changed, reply [SILENT].',
    script: null,
    no_agent: false,
    schedule: { kind: 'cron', expr: '0 9 * * *', display: '0 9 * * *' },
    schedule_display: '0 9 * * *',
    enabled: true,
    state: 'scheduled',
    created_at: dayjs().subtract(3, 'day').toISOString(),
    next_run_at: dayjs().add(9, 'hour').toISOString(),
    repeat: { times: null, completed: 12 },
    read: true,
    watching: false,
  },
  {
    id: 'a11ce0000001',
    name: 'One-time backup summary',
    prompt: 'Summarize the backup result once.',
    script: null,
    no_agent: false,
    schedule: { kind: 'once', run_at: dayjs().subtract(30, 'minute').toISOString(), display: 'once in 30m' },
    schedule_display: 'once in 30m',
    enabled: false,
    state: 'completed',
    created_at: dayjs().subtract(1, 'hour').toISOString(),
    next_run_at: dayjs().subtract(30, 'minute').toISOString(),
    repeat: { times: 1, completed: 1 },
    read: true,
    watching: true,
  },
]

const mockMsgs = (cron) => [
  {
    id: 339,
    target_id: cron.id,
    created_at: dayjs().subtract(3, 'minute').toISOString(),
    payload: {
      event_type: 'job:end',
      context: {
        job_id: cron.id,
        job_name: cron.name,
        success: true,
        silent: true,
        no_agent: Boolean(cron.no_agent),
        response: '[SILENT]',
        error: null,
        delivery_error: null,
      },
    },
  },
  {
    id: 343,
    target_id: cron.id,
    created_at: dayjs().subtract(1, 'minute').toISOString(),
    payload: {
      event_type: 'job:end',
      context: {
        job_id: cron.id,
        job_name: cron.name,
        success: true,
        silent: false,
        no_agent: Boolean(cron.no_agent),
        response: 'Google News: Example headline\nhttps://news.google.com/example',
        error: null,
        delivery_error: 'no delivery target resolved for deliver=origin',
      },
    },
  },
  {
    id: 344,
    target_id: cron.id,
    created_at: dayjs().toISOString(),
    payload: {
      event_type: 'job:thinking',
      context: {
        session_id: `cron_${cron.id}_debug`,
        thinking_process: [
          { role: 'user', content: 'Run the scheduled task and report only meaningful output.' },
          { role: 'assistant', reasoning: 'The script output is unchanged, so this run should stay quiet.', content: '[SILENT]', finish_reason: 'stop' },
        ],
      },
    },
  },
]

const refreshCrons = async () => {
  loading.value = true
  try {
    if (isLayoutDebug) {
      const all = mockCrons()
      const filtered = showPaused.value ? all : all.filter((cron) => cron.enabled)
      pagination.value.totalItems = filtered.length
      pagination.value.totalPages = Math.ceil(filtered.length / pagination.value.limit)
      const offset = pagination.value.page * pagination.value.limit
      crons.value = filtered.slice(offset, offset + pagination.value.limit)
    } else {
      const offset = pagination.value.page * pagination.value.limit
      const sortStr = sortOrder.value === 1 ? 'asc' : 'desc'
      const params = new URLSearchParams({
        include_paused: showPaused.value,
        limit: pagination.value.limit,
        offset: offset,
        sort_by: sortField.value,
        sort_order: sortStr,
      })
      const data = await requestJson(`/api/v1/crons?${params}`)
      crons.value = data.data || []
      pagination.value.totalItems = data.total || 0
      pagination.value.totalPages = Math.ceil(pagination.value.totalItems / pagination.value.limit)
    }
  } catch (err) {
    toast.add({ severity: 'error', summary: t('error'), detail: err.message, life: 4000 })
  } finally {
    loading.value = false
  }
}

const loadMessages = async (cron) => {
  if (!cron) return
  messageLoading.value = true
  messageError.value = ''
  try {
    if (isLayoutDebug) {
      selectedMessages.value = mockMsgs(cron)
    } else {
      const data = await requestJson(`/api/v1/crons/${cron.id}/msgs`)
      selectedMessages.value = data.data || []
    }
  } catch (err) {
    messageError.value = err.message
  } finally {
    messageLoading.value = false
  }
}

const refreshAll = async () => {
  await refreshCrons()
  if (selectedCron.value) await loadMessages(selectedCron.value)
}

const openCron = async (cron) => {
  selectedCronId.value = cron.id
  drawerVisible.value = true
  if (!cron.read) {
    await toggleRead(cron, { refreshMessages: false })
  }
  await loadMessages(cron)
}

const toggleRead = async (cron, options = {}) => {
  if (!cron) return
  if (isLayoutDebug) {
    cron.read = !cron.read
  } else {
    await requestJson(`/api/v1/crons/${cron.id}/read`, { method: 'POST' })
  }
  await refreshCrons()
  if (options.refreshMessages !== false && selectedCronId.value === cron.id) await loadMessages(cron)
}

const toggleWatch = async (cron) => {
  if (!cron) return
  if (isLayoutDebug) cron.watching = !cron.watching
  else await requestJson(`/api/v1/crons/${cron.id}/watch`, { method: 'POST' })
  await refreshCrons()
}

const toggleActive = async (cron) => {
  if (!cron) return
  const action = cron.enabled && cron.state !== 'paused' ? 'pause' : 'resume'
  if (isLayoutDebug) {
    cron.enabled = action !== 'pause'
    cron.state = action === 'pause' ? 'paused' : 'scheduled'
  } else {
    await requestJson(`/api/v1/crons/${cron.id}/${action}`, { method: 'POST' })
  }
  await refreshCrons()
}

const confirmDelete = (cron) => {
  confirm.require({
    message: t('confirm_delete_cron', { name: cron.name || cron.id }),
    header: t('delete_cron'),
    icon: 'pi pi-exclamation-triangle',
    rejectProps: { label: t('cancel'), icon: 'pi pi-times', severity: 'secondary', outlined: true },
    acceptProps: { label: t('delete'), icon: 'pi pi-trash', severity: 'danger' },
    accept: () => deleteCron(cron),
  })
}

const deleteCron = async (cron) => {
  if (isLayoutDebug) {
    crons.value = crons.value.filter((item) => item.id !== cron.id)
  } else {
    await requestJson(`/api/v1/crons/${cron.id}`, { method: 'DELETE' })
    await refreshCrons()
  }
  if (selectedCronId.value === cron.id) {
    selectedCronId.value = null
    selectedMessages.value = []
    drawerVisible.value = false
  }
}

const markAllRead = async () => {
  if (isLayoutDebug) {
    crons.value.forEach((cron) => { cron.read = true })
  } else {
    await requestJson('/api/v1/crons/read-all', { method: 'POST' })
    await refreshCrons()
  }
}

const openActionMenu = (event, cron) => {
  activeCron.value = cron
  actionPopover.value.toggle(event)
}

const toggleSort = (field) => {
  if (sortField.value === field) sortOrder.value *= -1
  else {
    sortField.value = field
    sortOrder.value = field === 'name' ? 1 : -1
  }
  refreshCrons()
}

const sortIcon = (field) => {
  if (sortField.value !== field) return 'pi pi-sort-alt'
  return sortOrder.value === 1 ? 'pi pi-sort-amount-up-alt' : 'pi pi-sort-amount-down'
}

const sortValue = (cron, field) => {
  if (field === 'name') return (cron.name || cron.id || '').toLowerCase()
  const value = cron[field]
  if (!value) {
    if (field === 'next_run_at' || field === 'created_at') {
      return sortOrder.value === 1 ? Infinity : -Infinity
    }
    return 0
  }
  return dayjs(value).valueOf()
}

const formatDetailedTime = (value) => {
  currentLocale.value
  return value ? dayjs(value).format('LL LTS') : '-'
}
const formatTime = (value) => {
  currentLocale.value
  if (!value) return '-'
  return dayjs(value).fromNow()
}
const formatCreatedTime = (value) => showDetailedCreatedTime.value ? formatDetailedTime(value) : formatTime(value)

const nextRunText = (cron) => {
  const repeat = cron.repeat || {}
  const repeatCompleted = repeat.times !== null && repeat.times !== undefined && repeat.completed >= repeat.times
  if (cron.state === 'completed' || repeatCompleted) return t('runs_completed', { count: repeat.completed || 0 })
  if (!cron.next_run_at) return '-'
  return formatTime(cron.next_run_at)
}

const scheduleText = (cron) => {
  currentLocale.value
  switch (cron.schedule.kind) {
    case 'interval':
      return t('schedule_every', { duration: dayjs.duration(cron.schedule.minutes, 'minutes').humanize() })
    case 'cron':
      return cronText(cron.schedule.expr)
    case 'once':
      return formatScheduleDate(cron.schedule.run_at)
  }
}

const scheduleIcon = (cron) => cron.schedule.kind === 'once' ? 'pi-calendar-clock' : 'pi-clock'

const cronText = (expr) => {
  if (!expr) return '-'
  try {
    const text = cronstrue.toString(expr, {
      locale: cronstrueLocale(currentLocale.value),
      use24HourTimeFormat: true,
    })
    return currentLocale.value.startsWith('zh') ? spaceChineseCronText(text) : text
  } catch {
    return expr
  }
}

const formatScheduleDate = (value) => {
  currentLocale.value
  if (!value) return '-'
  return dayjs(value).format('LLL')
}

const stateText = (state) => t(`state_${state || 'unknown'}`)
const stateSeverity = (state) => {
  if (state === 'paused') return 'warn'
  if (state === 'scheduled') return 'success'
  if (state === 'error') return 'danger'
  if (state === 'completed') return 'secondary'
  return 'info'
}

const eventTypeText = (eventType) => {
  if (eventType === 'job:end') return t('event_job_end')
  if (eventType === 'job:thinking') return t('event_job_thinking')
  return eventType || t('event_unknown')
}

const messageText = (text) => text === '[SILENT]' ? t('silent') : text

const thinkingRoleIcon = (role) => role === 'assistant' ? 'pi-microchip-ai' : 'pi-play'

const extraEntryFields = (entry) => {
  const extra = { ...entry }
  delete extra.role
  delete extra.content
  delete extra.reasoning
  delete extra.tool_calls
  return Object.keys(extra).length ? extra : null
}

const onLangClick = (event) => langMenu.value.toggle(event)

const applyTheme = (dark) => {
  document.documentElement.classList.toggle('p-dark', dark)
}

const toggleTheme = () => {
  isDark.value = !isDark.value
  applyTheme(isDark.value)
  localStorage.setItem('theme', isDark.value ? 'dark' : 'light')
}

onMounted(() => {
  const savedTheme = localStorage.getItem('theme')
  isDark.value = savedTheme === 'dark' || (!savedTheme && window.matchMedia('(prefers-color-scheme: dark)').matches)
  applyTheme(isDark.value)
  refreshCrons()
})
</script>

<style scoped>
.header-glass {
  position: sticky;
  top: 0;
  z-index: 1000;
  width: 100%;
  padding: 0.5rem 1rem;
  border-radius: 0;
  background: color-mix(in srgb, var(--p-surface-0) 60%, transparent);
  border: 1px solid color-mix(in srgb, var(--p-surface-200) 20%, transparent);
  backdrop-filter: blur(12px);
}

.p-dark .header-glass,
:global(html.p-dark) .header-glass {
  background: color-mix(in srgb, var(--p-surface-900) 60%, transparent);
  border-color: color-mix(in srgb, var(--p-surface-700) 30%, transparent);
}

.title-block,
.drawer-header,
.sortable-header,
.msg-type-row,
.tool-heading {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.drawer-header {
  min-width: 0;
  flex: 1;
}

.title-block i {
  font-size: 1.5rem;
  color: var(--p-primary-500);
}

.actions-group {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.toolbar-title {
  font-weight: 700;
}

.main-container {
  width: 100%;
  max-width: 1220px;
  margin: 0 auto;
  padding: 1.25rem;
}

.event-view {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.event-toolbar {
  border-radius: 0.5rem;
}

.table-container {
  width: 100%;
  overflow: hidden;
  border-radius: 0.5rem;
  background: var(--p-content-background, var(--p-surface-0));
  box-shadow: var(--p-card-shadow);
}

.p-dark .table-container,
:global(html.p-dark) .table-container {
  background: var(--p-content-background, var(--p-surface-900));
}

.sortable-header {
  cursor: pointer;
}

.time-toggle {
  width: 2rem;
  height: 2rem;
  padding: 0;
}

.cron-icon {
  flex: 0 0 auto;
  color: var(--p-text-muted-color);
  font-size: 1.5rem;
}

.cron-icon.watched {
  color: var(--p-primary-color);
}

.cron-label {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  min-width: 0;
}

.cron-name {
  border: 0;
  padding: 0;
  background: transparent;
  color: var(--p-text-color);
  cursor: pointer;
  font: inherit;
  text-align: left;
  transition: color 0.2s;
}

.cron-label-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cron-name:hover {
  color: var(--p-primary-color);
}

.cron-subtext,
.msg-time {
  color: var(--p-text-muted-color);
  font-size: 0.8125rem;
  line-height: 1.4;
}

.action-buttons {
  display: flex;
  justify-content: flex-end;
}

:deep(.unread-badge > .p-badge) {
  font-size: 0;
  height: 0.7rem !important;
  line-height: 0.7rem !important;
  min-width: 0.7rem !important;
  padding: 0;
}

.placeholder-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4rem;
  padding: 8rem 2rem;
  background: var(--p-surface-50);
  border: 2px dashed var(--p-surface-300);
  border-radius: var(--p-border-radius);
}

.p-dark .placeholder-container,
:global(html.p-dark) .placeholder-container {
  background: var(--p-surface-900);
  border-color: var(--p-surface-600);
}

.placeholder-icon {
  color: var(--p-primary-500);
  font-size: 3rem;
  opacity: 0.5;
}

.drawer-content {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 0.25rem 0.25rem 1rem;
}

.trigger-panel pre,
.message-bubble,
.tool-bubble pre {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.trigger-panel pre {
  color: var(--p-text-color);
  font-size: 0.875rem;
  line-height: 1.5;
}

.event-msg-card {
  display: flex;
  flex-direction: column;
  gap: 0.625rem;
  border: 1px solid var(--p-content-border-color);
  background: var(--p-content-background);
  border-radius: 0.75rem;
  padding: 0.75rem;
  box-shadow: var(--p-card-shadow);
}

.chat-row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 0.625rem;
  align-items: flex-start;
}

.thinking-role-icon {
  color: var(--p-text-muted-color);
  padding-top: 0.75rem;
}

.chat-stack {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 0.5rem;
}

.message-bubble {
  border-radius: 0.75rem;
  padding: 0.625rem 0.75rem;
  border: 1px solid var(--p-content-border-color);
  background: var(--p-content-background);
  color: var(--p-text-muted-color);
  line-height: 1.5;
}

.tool-bubble {
  overflow: hidden;
  font-size: 0.875rem;
}

.tool-bubble :deep(.p-panel-header) {
  padding: 0.375rem 0.5rem;
}

.tool-bubble :deep(.p-panel-content) {
  padding: 0.5rem;
  color: var(--p-text-muted-color);
}

.tool-heading {
  color: var(--p-text-color);
}

.empty-messages {
  padding: 2rem 0;
  color: var(--p-text-muted-color);
  text-align: center;
}

.popover-menu {
  display: flex;
  flex-direction: column;
  min-width: 10rem;
  gap: 0.125rem;
}

.popover-menu-item {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  padding: 0.5rem 0.75rem;
  border-radius: 0.375rem;
  cursor: pointer;
  font-size: 0.875rem;
  color: var(--p-text-color);
  transition: background 0.15s;
}

.popover-menu-item:hover {
  background: var(--p-surface-100);
}

.p-dark .popover-menu-item:hover,
:global(html.p-dark) .popover-menu-item:hover {
  background: var(--p-surface-700);
}

.popover-menu-item.danger {
  color: var(--p-red-500);
}

.popover-separator {
  height: 1px;
  background: var(--p-surface-200);
  margin: 0.25rem 0;
}

.p-dark .popover-separator,
:global(html.p-dark) .popover-separator {
  background: var(--p-surface-700);
}

@media (max-width: 640px) {
  .header-glass {
    padding: 0.5rem;
  }

  .header-glass :deep(.p-toolbar) {
    flex-wrap: nowrap;
  }

  .header-glass :deep(.p-toolbar-center) {
    flex: 1 1 auto;
    min-width: 0;
  }

  .header-glass :deep(.p-toolbar-end) {
    flex: 0 0 auto;
  }

  .main-container {
    padding: 0.75rem;
  }

  .title-block {
    display: none;
  }

  .actions-group {
    gap: 0.25rem;
  }
}

@media (max-width: 480px) {
  .show-paused-control {
    display: none;
  }

  .placeholder-container {
    padding: 6rem 1rem;
  }
}
</style>
