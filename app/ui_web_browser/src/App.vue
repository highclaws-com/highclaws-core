<template>
  <div class="browser-app" :class="{ 'fullscreen-mode': fullscreenMode, 'rotate-clockwise': rotateDirection === 'clockwise', 'rotate-counterclockwise': rotateDirection === 'counterclockwise' }">
    <Drawer v-model:visible="drawerVisible" :modal="false" position="left" class="tabs-drawer" :base-z-index="3000">
      <template #container="{ closeCallback }">
        <aside class="drawer-shell">
          <div class="drawer-header">
            <span class="drawer-title"><i class="pi pi-clone" />{{ t('tabs') }}</span>
            <div class="drawer-header-actions">
              <Button icon="pi pi-plus" rounded size="small" :aria-label="t('new_tab')" v-tooltip.bottom="t('new_tab')" @click="newTab" />
              <Button icon="pi pi-refresh" text rounded size="small" :aria-label="t('refresh_tabs')" v-tooltip.bottom="t('refresh_tabs')" @click="loadTabs" />
              <Button icon="pi pi-times" text rounded size="small" :aria-label="t('close_drawer')" v-tooltip.bottom="t('close_drawer')" @click="closeCallback" />
            </div>
          </div>

          <div class="tab-list">
            <button
              v-for="tab in tabs"
              :key="tab.id"
              class="tab-item"
              :class="{ active: tab.id === activeTargetId }"
              v-tooltip.right="t('switch_tab')"
              @click="switchTab(tab.id)"
            >
              <img v-if="tab.faviconUrl" class="favicon" :src="tab.faviconUrl" alt="" />
              <span v-else class="favicon fallback"><i class="pi pi-globe" /></span>
              <span class="tab-text">
                <span class="tab-title">{{ tab.title || 'Untitled' }}</span>
                <span class="tab-url">{{ tab.url || 'about:blank' }}</span>
              </span>
              <Button
                icon="pi pi-times"
                text
                rounded
                size="small"
                class="close-tab"
                v-tooltip.left="t('close_tab')"
                @click.stop="closeTab(tab.id)"
              />
            </button>
          </div>
        </aside>
      </template>
    </Drawer>

    <Toolbar class="header-glass">
      <template #start>
        <Button icon="pi pi-home" text rounded class="drawer-toggle" :aria-label="t('console')" v-tooltip.bottom="t('console')" @click="goConsole" />
        <div class="title-block">
          <span class="toolbar-title">{{ t('app_title') }}</span>
        </div>
      </template>
      <template #end>
        <div class="actions-group">
          <Button
            :icon="isDark ? 'pi pi-sun' : 'pi pi-moon'"
            text
            rounded
            v-tooltip.bottom="isDark ? t('light_mode') : t('dark_mode')"
            @click="toggleTheme"
          />
          <Button
            icon="pi pi-language"
            text
            rounded
            v-tooltip.bottom="t('language')"
            @click="onLangClick"
            aria-haspopup="true"
            aria-controls="lang_menu"
          />
          <Menu ref="langMenu" id="lang_menu" :model="langItems" :popup="true" />
        </div>
      </template>
    </Toolbar>

    <main class="stage">
      <section class="theater-card">
        <div class="theater-header">
          <div class="theater-controls">
            <div class="tabs-control">
              <Button icon="pi pi-clone" rounded text size="small" :aria-label="t('open_tabs')" v-tooltip.bottom="t('open_tabs')" @click="drawerVisible = true" />
            </div>
            <div class="nav-controls">
              <Button icon="pi pi-arrow-left" rounded text size="small" :aria-label="t('back')" v-tooltip.bottom="t('back')" @click="navigateBack" />
              <Button icon="pi pi-arrow-right" rounded text size="small" :aria-label="t('forward')" v-tooltip.bottom="t('forward')" @click="navigateForward" />
              <Button icon="pi pi-refresh" rounded text size="small" :aria-label="t('refresh')" v-tooltip.bottom="t('refresh')" @click="reloadTab" />
            </div>
          </div>
          <div class="address-pill">
            <span class="live-dot" :class="{ off: !streaming }" :title="streaming ? t('streaming') : t('off')" />
            <i class="pi pi-lock" />
            <span class="address-text">{{ activeTab?.url || t('waiting_for_tab') }}</span>
          </div>
          <Button
            :icon="fullscreenMode ? 'pi pi-window-minimize' : 'pi pi-window-maximize'"
            text
            size="small"
            :aria-label="fullscreenMode ? t('exit_fullscreen') : t('fullscreen')"
            v-tooltip.bottom="fullscreenMode ? t('exit_fullscreen') : t('fullscreen')"
            @click="toggleFullscreenMode"
          />
        </div>

        <div class="theater-view">
          <iframe v-if="streamSrc" :src="streamSrc" allow="clipboard-read *; clipboard-write *; autoplay" />
        </div>
      </section>
    </main>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import Button from 'primevue/button'
import Drawer from 'primevue/drawer'
import Menu from 'primevue/menu'
import Toolbar from 'primevue/toolbar'
import Tooltip from 'primevue/tooltip'
import { useTranslation } from 'i18next-vue'

const { i18next, t } = useTranslation()
const vTooltip = Tooltip

const drawerVisible = ref(false)
const tabs = ref([])
const activeTargetId = ref('')
const streamSrc = ref('')
const streaming = ref(false)
const isDark = ref(false)
const fullscreenMode = ref(false)
const rotateDirection = ref('none')
const config = ref({ streamUrl: '../web-browser-webrtc/?usr=admin&pwd=admin&cast=1&mute_chat=1' })
let refreshTimer
let streamStatusTimer

const apiBase = (import.meta.env.BASE_URL || '').replace(/\/$/, '')

const activeTab = computed(() => tabs.value.find((tab) => tab.id === activeTargetId.value) || tabs.value[0])

const langMenu = ref()
const langItems = [
  { label: 'English', command: () => i18next.changeLanguage('en') },
  { label: '中文', command: () => i18next.changeLanguage('zh') },
  { label: 'Français', command: () => i18next.changeLanguage('fr') },
  { label: '日本語', command: () => i18next.changeLanguage('ja') }
]

const onLangClick = (event) => {
  langMenu.value.toggle(event)
}

const goConsole = () => {
  window.location.href = '/console'
}

const syncBrowserColorScheme = async (reloadActive = false) => {
  await api('/api/color-scheme', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      scheme: isDark.value ? 'dark' : 'light',
      reloadTargetId: reloadActive ? activeTargetId.value || activeTab.value?.id : undefined
    })
  }).catch(() => null)
}

const applyTheme = (dark) => {
  const html = document.documentElement
  if (dark) {
    html.classList.add('p-dark')
  } else {
    html.classList.remove('p-dark')
  }
}

const toggleTheme = () => {
  isDark.value = !isDark.value
  applyTheme(isDark.value)
  localStorage.setItem('theme', isDark.value ? 'dark' : 'light')
  syncBrowserColorScheme(true)
}

const getOrientationAngle = () => {
  if (typeof window.orientation === 'number') {
    return window.orientation
  }
  return window.screen?.orientation?.angle || 0
}

const toggleFullscreenMode = () => {
  if (fullscreenMode.value) {
    fullscreenMode.value = false
    rotateDirection.value = 'none'
    return
  }

  fullscreenMode.value = true
  updateFullscreenLayout()
}

const updateFullscreenLayout = () => {
  if (!fullscreenMode.value) return

  if (window.innerHeight <= window.innerWidth) {
    rotateDirection.value = 'none'
    return
  }

  rotateDirection.value = Math.abs(getOrientationAngle()) === 180 ? 'counterclockwise' : 'clockwise'
}

const api = async (path, options = {}) => {
  const response = await fetch(`${apiBase}${path}`, options)
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(body.error || response.statusText)
  }
  return response.json()
}

const loadConfig = async () => {
  config.value = await api('/api/config')
}

const loadTabs = async () => {
  tabs.value = await api('/api/tabs')
  if (!activeTargetId.value && tabs.value.length > 0) {
    activeTargetId.value = tabs.value[0].id
  }
}

const loadStreamStatus = async () => {
  const status = await api('/api/stream-status').catch(() => ({ streaming: false }))
  streaming.value = Boolean(status.streaming)
}

const switchTab = async (id) => {
  if (!id) return
  await api(`/api/switch-tab/${encodeURIComponent(id)}`, { method: 'POST' })
  activeTargetId.value = id
  await syncBrowserColorScheme()
  await loadTabs()
}

const closeTab = async (id) => {
  await api(`/api/close-tab/${encodeURIComponent(id)}`, { method: 'POST' })
  if (activeTargetId.value === id) {
    activeTargetId.value = ''
  }
  await loadTabs()
}

const newTab = async () => {
  const result = await api('/api/new-tab', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url: 'https://www.google.com' })
  })
  if (result.id) {
    await switchTab(result.id)
  } else {
    await loadTabs()
  }
}

const targetPath = (base) => {
  const id = activeTargetId.value || activeTab.value?.id
  return id ? `${base}/${encodeURIComponent(id)}` : base
}

const navigateBack = async () => {
  await api(targetPath('/api/back'), { method: 'POST' })
  await loadTabs()
}

const navigateForward = async () => {
  await api(targetPath('/api/forward'), { method: 'POST' })
  await loadTabs()
}

const reloadTab = async () => {
  await api(targetPath('/api/reload'), { method: 'POST' })
  await loadTabs()
}

const startStream = () => {
  const url = new URL(config.value.streamUrl, window.location.href)
  url.searchParams.set('_stream', String(Date.now()))
  streamSrc.value = url.toString()
}

onMounted(async () => {
  window.addEventListener('resize', updateFullscreenLayout)
  window.addEventListener('orientationchange', updateFullscreenLayout)
  window.visualViewport?.addEventListener('resize', updateFullscreenLayout)

  const savedTheme = localStorage.getItem('theme')
  if (savedTheme === 'dark' || (!savedTheme && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
    isDark.value = true
  }
  applyTheme(isDark.value)

  await loadConfig()
  await loadTabs()

  const targetId = new URLSearchParams(window.location.search).get('targetId')
  if (targetId) {
    await switchTab(targetId)
  }

  await syncBrowserColorScheme(true)

  startStream()
  await loadStreamStatus()
  refreshTimer = window.setInterval(loadTabs, 3000)
  streamStatusTimer = window.setInterval(loadStreamStatus, 3000)
})

onUnmounted(() => {
  window.removeEventListener('resize', updateFullscreenLayout)
  window.removeEventListener('orientationchange', updateFullscreenLayout)
  window.visualViewport?.removeEventListener('resize', updateFullscreenLayout)
  window.clearInterval(refreshTimer)
  window.clearInterval(streamStatusTimer)
})
</script>

<style scoped>
.browser-app {
  position: relative;
  z-index: 1;
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.drawer-shell {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: var(--p-surface-0);
  color: var(--p-surface-900);
}

.p-dark .drawer-shell {
  background: var(--p-surface-900);
  color: var(--p-surface-0);
}

.drawer-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1rem;
  padding: 1rem;
  border-bottom: 1px solid var(--p-surface-200);
}

.p-dark .drawer-header {
  border-color: var(--p-surface-700);
}

.drawer-title {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  font-size: 0.85rem;
  font-weight: 500;
}

.drawer-header-actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.tab-list {
  flex: 1;
  overflow: auto;
  padding: 0 0.75rem 1rem;
}

.tab-item {
  width: 100%;
  display: grid;
  grid-template-columns: 1.25rem minmax(0, 1fr) auto;
  align-items: center;
  gap: 0.75rem;
  border: 1px solid transparent;
  border-radius: 0.9rem;
  padding: 0.75rem;
  color: inherit;
  background: transparent;
  cursor: pointer;
  text-align: left;
}

.tab-item:hover,
.tab-item.active {
  border-color: rgba(34, 211, 238, 0.35);
  background: rgba(8, 145, 178, 0.16);
}

.favicon {
  width: 1.15rem;
  height: 1.15rem;
  border-radius: 0.25rem;
}

.favicon.fallback {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--p-surface-500);
}

.tab-text {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
}

.tab-title,
.tab-url {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tab-title {
  font-weight: 500;
}

.tab-url {
  color: var(--p-surface-500);
  font-size: 0.78rem;
}

.close-tab {
  opacity: 0.6;
}

/* Glass Effect */
.header-glass {
  backdrop-filter: blur(12px);
  border: 1px solid color-mix(in srgb, var(--p-surface-200) 20%, transparent);
}

.p-dark .header-glass {
  border-color: color-mix(in srgb, var(--p-surface-700) 30%, transparent);
}

/* Header */
.header-glass {
  position: sticky;
  top: 0;
  width: 100%;
  background: color-mix(in srgb, var(--p-surface-0) 60%, transparent);
  border-radius: 0;
  z-index: 1000;
  padding: 0.5rem 1rem;
}

.p-dark .header-glass {
  background: color-mix(in srgb, var(--p-surface-900) 60%, transparent);
}

.actions-group {
  display: flex;
  align-items: center;
  gap: 1.5rem;
}

.drawer-toggle {
  margin-right: 0.7rem;
}

.title-block {
  display: flex;
  flex-direction: column;
  gap: 0.15rem;
  min-width: 0;
}

.toolbar-title {
  max-width: 34vw;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 400;
}

.theater-controls {
  display: flex;
  align-items: center;
  gap: 0.35rem;
}

.tabs-control,
.nav-controls {
  display: flex;
  align-items: center;
  padding: 0.25rem;
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.62);
}

.nav-controls {
  gap: 0.35rem;
}

.live-dot {
  width: 0.7rem;
  height: 0.7rem;
  flex: 0 0 0.7rem;
  border-radius: 50%;
  background: #ef4444;
  box-shadow: 0 0 0 0 rgba(239, 68, 68, 0.75);
  animation: pulse 1.6s infinite;
}

.live-dot.off {
  background: #64748b;
  box-shadow: none;
  animation: none;
}

.stage {
  flex: 1;
  width: 100%;
  padding: 0.75rem clamp(0.35rem, 1vw, 1rem) 1rem;
  overflow: hidden;
}

.theater-card {
  width: min(100%, calc((100vh - 9.5rem) * 16 / 9));
  max-width: 100%;
  margin: 0 auto;
  border: 1px solid rgba(148, 163, 184, 0.2);
  border-radius: 1.4rem;
  overflow: hidden;
  background: rgba(2, 6, 23, 0.76);
  box-shadow: 0 1.5rem 5rem rgba(0, 0, 0, 0.35);
}

.theater-header {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  gap: 1rem;
  align-items: center;
  padding: 0.8rem 1rem;
  border-bottom: 1px solid rgba(148, 163, 184, 0.16);
}

.address-pill {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-width: 0;
  padding: 0.55rem 0.85rem;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.85);
  color: #cbd5e1;
}

.address-text {
  min-width: 0;
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.theater-view {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 9;
  background: var(--p-surface-50);
}

.p-dark .theater-view {
  background: var(--p-surface-900);
}

.theater-view iframe {
  width: 100%;
  height: 100%;
  border: 0;
  display: block;
}

.fullscreen-mode {
  position: fixed;
  inset: 0;
  z-index: 2000;
  min-height: 100vh;
  min-height: 100dvh;
  background: #000;
  overflow: hidden;
}

.fullscreen-mode .header-glass {
  display: none;
}

.fullscreen-mode .stage {
  position: fixed;
  inset: 0;
  padding: 0;
  overflow: hidden;
}

.fullscreen-mode .theater-card {
  width: 100vw;
  height: 100vh;
  width: 100dvw;
  height: 100dvh;
  border: 0;
  border-radius: 0;
  box-shadow: none;
  display: flex;
  flex-direction: column;
}

.fullscreen-mode .theater-view {
  flex: 1;
  aspect-ratio: auto;
}

.fullscreen-mode.rotate-clockwise .theater-card {
  width: 100vh;
  height: 100vw;
  width: 100dvh;
  height: 100dvw;
  transform: rotate(90deg) translateY(-100%);
  transform-origin: top left;
}

.fullscreen-mode.rotate-counterclockwise .theater-card {
  width: 100vh;
  height: 100vw;
  width: 100dvh;
  height: 100dvw;
  transform: rotate(-90deg) translateX(-100%);
  transform-origin: top left;
}

@keyframes pulse {
  0% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0.72); }
  70% { box-shadow: 0 0 0 0.55rem rgba(239, 68, 68, 0); }
  100% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0); }
}

@media (max-width: 760px) {
  .actions-group {
    gap: 0.75rem;
  }

  .toolbar-title {
    max-width: 48vw;
  }

  .stage {
    padding: 0.5rem 0 0.75rem;
  }

  .theater-card {
    width: 100%;
    border-left: 0;
    border-right: 0;
    border-radius: 0.75rem;
  }
}

@media (max-width: 520px) {
  .theater-header {
    grid-template-columns: 1fr auto;
    gap: 0.7rem;
  }

  .theater-controls {
    width: max-content;
    max-width: 100%;
    justify-self: center;
    grid-column: 1 / -1;
  }
}

.fullscreen-mode .stage {
  padding: 0;
}

.fullscreen-mode .theater-card {
  width: 100vw;
  height: 100vh;
  width: 100dvw;
  height: 100dvh;
  max-width: none;
  margin: 0;
  border: 0;
  border-radius: 0;
}

.fullscreen-mode.rotate-clockwise .theater-card,
.fullscreen-mode.rotate-counterclockwise .theater-card {
  width: 100vh;
  height: 100vw;
  width: 100dvh;
  height: 100dvw;
}
</style>
