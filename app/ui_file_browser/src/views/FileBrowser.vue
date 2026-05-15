<template>
  <section class="browser-card">
    <div class="mobile-path" :class="{ hidden: !showMobileBreadcrumb }">
      <Breadcrumb :home="breadcrumbHome" :model="breadcrumbItems" class="path-breadcrumb" />
    </div>

    <div class="browser-toolbar">
      <Breadcrumb :home="breadcrumbHome" :model="breadcrumbItems" class="path-breadcrumb desktop-path" />

      <span class="search-box desktop-search">
        <i class="pi pi-search" />
        <InputText v-model="searchQuery" :placeholder="t('search_placeholder')" @focus="searchOpen = true" />
      </span>

      <div class="toolbar-actions">
        <Button icon="pi pi-search" text rounded class="mobile-search-button" :aria-label="t('mobile_search')" @click="searchOpen = true" />
        <Button icon="pi pi-refresh" :label="t('refresh')" outlined @click="handleRefresh" />
        <FileUpload mode="basic" name="file" multiple customUpload auto :chooseLabel="t('upload')" @uploader="uploadFile" />
      </div>
    </div>

    <div class="sub-actions">
      <Button icon="pi pi-folder-plus" :label="t('new_folder')" text @click="newFolderOpen = true" />
      <span v-if="selectedItem" class="selected-item">
        {{ t('selected') }}: {{ selectedItem.name }}
      </span>
      <Button v-if="selectedItem" icon="pi pi-copy" :label="t('copy_here')" text @click="copySelectedItem" />
      <Button v-if="selectedItem" icon="pi pi-arrow-right" :label="t('move_here')" text @click="moveSelectedItem" />
    </div>

    <DataTable
      :value="files"
      :loading="loading"
      dataKey="path"
      stripedRows
      responsiveLayout="scroll"
      class="file-table"
      :emptyMessage="t('empty')"
      :rowClass="rowClass"
      @row-click="queueSelectItem($event.data)"
      @row-dblclick="openItemFromDoubleClick($event.data)"
      @sort="onSort"
    >
      <Column field="name" :header="t('name')" sortable>
        <template #body="{ data }">
          <button class="name-cell" :class="{ highlight: data.path === highlightedPath }" @click.stop="queueSelectItem(data)" @dblclick.stop="openItemFromDoubleClick(data)">
            <i :class="fileIcon(data)" />
            <span>{{ data.name }}</span>
          </button>
        </template>
      </Column>
      <Column field="size" :header="t('size')" sortable class="size-column">
        <template #body="{ data }">{{ data.isDir ? '-' : formatSize(data.size) }}</template>
      </Column>
      <Column field="mtime" :header="t('modified')" sortable class="date-column">
        <template #body="{ data }">{{ formatDate(data.mtime) }}</template>
      </Column>
      <Column :header="t('actions')" class="actions-column">
        <template #body="{ data }">
          <div class="row-actions">
            <Button icon="pi pi-eye" text rounded size="small" :aria-label="t('preview')" :disabled="data.isDir" @click.stop="previewFile(data)" />
            <Button icon="pi pi-download" text rounded size="small" :aria-label="t('download')" :disabled="data.isDir" @click.stop="downloadFile(data)" />
            <Button icon="pi pi-copy" text rounded size="small" :aria-label="t('copy_path')" @click.stop="copyPath(data.path)" />
            <Button icon="pi pi-pencil" text rounded size="small" :aria-label="t('rename')" @click.stop="startRename(data)" />
            <Button icon="pi pi-trash" text rounded severity="danger" size="small" :aria-label="t('delete')" @click.stop="deleteItem(data)" />
          </div>
        </template>
      </Column>
    </DataTable>

    <Paginator
      v-if="pagination.totalPages > 1"
      :rows="pagination.limit"
      :totalRecords="pagination.totalItems"
      :first="(pagination.page - 1) * pagination.limit"
      @page="onPage"
    />

    <Dialog v-model:visible="searchOpen" modal maximizable :header="t('search')" class="search-dialog">
      <div class="overlay-search">
        <IconField>
          <InputIcon class="pi pi-search" />
          <InputText v-model="searchQuery" autofocus :placeholder="t('search_placeholder')" />
        </IconField>
        <div class="result-list">
          <h3>{{ t('search_results') }}</h3>
          <button v-for="result in searchResults" :key="result.item_key" class="result-item" @click="openSearchResult(result)">
            <strong>{{ result.paths?.[0]?.path }}</strong>
            <span v-if="result.snippet" v-html="result.snippet" />
          </button>
          <p v-if="!searchResults.length" class="muted">{{ t('no_results') }}</p>
        </div>
      </div>
    </Dialog>

    <Dialog v-model:visible="newFolderOpen" modal :header="t('new_folder')" class="small-dialog">
      <InputText v-model="folderName" class="full-input" :placeholder="t('folder_name')" @keyup.enter="createFolder" />
      <template #footer>
        <Button :label="t('cancel')" text @click="newFolderOpen = false" />
        <Button :label="t('create')" @click="createFolder" />
      </template>
    </Dialog>

    <Dialog v-model:visible="renameOpen" modal :header="t('rename')" class="small-dialog">
      <InputText v-model="renameName" class="full-input" @keyup.enter="renameItem" />
      <template #footer>
        <Button :label="t('cancel')" text @click="renameOpen = false" />
        <Button :label="t('save')" @click="renameItem" />
      </template>
    </Dialog>

    <ViewerModal
      v-if="selectedFile"
      :file="selectedFile"
      :apiBase="API_BASE"
      :hasNext="hasNext"
      :hasPrev="hasPrev"
      :currentDir="currentDir"
      @close="closeViewer"
      @next="previewRelative(1)"
      @prev="previewRelative(-1)"
    />
  </section>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useConfirm } from 'primevue/useconfirm'
import { useToast } from 'primevue/usetoast'
import { useRoute, useRouter } from 'vue-router'
import { useTranslation } from 'i18next-vue'
import axios from 'axios'
import Breadcrumb from 'primevue/breadcrumb'
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Dialog from 'primevue/dialog'
import FileUpload from 'primevue/fileupload'
import IconField from 'primevue/iconfield'
import InputIcon from 'primevue/inputicon'
import InputText from 'primevue/inputtext'
import Paginator from 'primevue/paginator'
import ViewerModal from '../components/Viewers/ViewerModal.vue'

const { t } = useTranslation()
const route = useRoute()
const router = useRouter()
const toast = useToast()
const confirm = useConfirm()

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || '/file-api'
const API_BASE = `${BACKEND_URL}/api`
const SEARCH_API_BASE = import.meta.env.VITE_SEARCH_API_URL

const currentDir = ref('/')
const files = ref([])
const loading = ref(false)
const selectedFile = ref(null)
const selectedItem = ref(null)
const highlightedPath = ref('')
const pagination = ref({ page: 1, limit: 10, totalItems: 0, totalPages: 1 })
const sortBy = ref('name')
const sortOrder = ref('asc')
const searchQuery = ref('')
const searchOpen = ref(false)
const searchResults = ref([])
const newFolderOpen = ref(false)
const folderName = ref('')
const renameOpen = ref(false)
const renameTarget = ref(null)
const renameName = ref('')
const showMobileBreadcrumb = ref(true)
let lastScrollY = 0
let searchTimer
let selectTimer

const breadcrumbHome = computed(() => ({ icon: 'pi pi-home', command: () => navigateTo('/') }))
const breadcrumbItems = computed(() => {
  const parts = currentDir.value.split('/').filter(Boolean)
  return parts.map((part, index) => ({
    label: part,
    command: () => navigateTo('/' + parts.slice(0, index + 1).join('/')),
  }))
})

const selectableFiles = computed(() => files.value.filter((file) => !file.isDir))
const selectedIndex = computed(() => selectableFiles.value.findIndex((file) => file.path === selectedFile.value?.path))
const hasNext = computed(() => selectedIndex.value >= 0 && (selectedIndex.value < selectableFiles.value.length - 1 || pagination.value.page < pagination.value.totalPages))
const hasPrev = computed(() => selectedIndex.value > 0 || pagination.value.page > 1)

const navigateTo = (dir) => {
  router.push({ path: dir === '/' ? '/' : dir, query: route.query })
}

const baseName = (filePath) => filePath.split('/').filter(Boolean).at(-1) || ''

const joinPath = (dir, name) => `${dir === '/' ? '' : dir}/${name}`.replace(/\/+/g, '/') || '/'

const selectItem = (item) => {
  selectedItem.value = item
}

const queueSelectItem = (item) => {
  clearTimeout(selectTimer)
  selectTimer = setTimeout(() => selectItem(item), 220)
}

const openItemFromDoubleClick = (item) => {
  clearTimeout(selectTimer)
  openItem(item)
}

const rowClass = (item) => ({
  'selected-row': item.path === selectedItem.value?.path,
})

const loadFiles = async (page = pagination.value.page || 1) => {
  loading.value = true
  try {
    const { data } = await axios.get(`${API_BASE}/files`, { params: { dir: currentDir.value, page, sortBy: sortBy.value, sortOrder: sortOrder.value } })
    files.value = data.items || []
    pagination.value = data.pagination || pagination.value
  } catch (err) {
    toast.add({ severity: 'error', summary: t('error'), detail: err.response?.data?.error || err.message, life: 3500 })
  } finally {
    loading.value = false
  }
}

const triggerReindex = async () => {
  if (!SEARCH_API_BASE) return
  try {
    const worktree = currentDir.value.split('/').filter(Boolean)[0]
    const indexUrl = worktree
      ? `${SEARCH_API_BASE}/index/${encodeURIComponent(worktree)}`
      : `${SEARCH_API_BASE}/index`
    await axios.post(indexUrl)
  } catch {
    // Indexing is best-effort; file operations should not fail because search indexing did.
  }
}

const handleRefresh = () => {
  loadFiles()
  triggerReindex()
}

const openItem = (item) => {
  if (item.isDir) navigateTo(item.path)
  else router.push({ path: item.path, query: { ...route.query, mode: 'preview' } })
}

const previewFile = (item) => {
  if (!item.isDir) router.push({ path: item.path, query: { ...route.query, mode: 'preview' } })
}

const previewRelative = async (offset) => {
  const next = selectableFiles.value[selectedIndex.value + offset]
  if (next) {
    router.push({ path: next.path, query: { ...route.query, mode: 'preview' } })
    return
  }

  const targetPage = pagination.value.page + (offset > 0 ? 1 : -1)
  if (targetPage < 1 || targetPage > pagination.value.totalPages) return
  await loadFiles(targetPage)
  const target = offset > 0 ? selectableFiles.value[0] : selectableFiles.value.at(-1)
  if (target) router.push({ path: target.path, query: { ...route.query, mode: 'preview' } })
}

const uploadFile = async ({ files: selected }) => {
  const filesToUpload = Array.from(selected || [])
  if (!filesToUpload.length) return
  if (filesToUpload.length > 5) {
    toast.add({ severity: 'warn', summary: t('upload'), detail: 'Only the first 5 files will be uploaded.', life: 3500 })
    filesToUpload.splice(5)
  }

  let uploaded = 0
  for (const file of filesToUpload) {
    const form = new FormData()
    form.append('file', file)
    try {
      await axios.post(`${API_BASE}/upload`, form, { params: { dir: currentDir.value } })
      uploaded += 1
    } catch (err) {
      toast.add({ severity: 'error', summary: file.name, detail: err.response?.data?.error || err.message, life: 3500 })
    }
  }
  if (uploaded) {
    toast.add({ severity: 'success', summary: t('success'), detail: t('uploaded'), life: 2200 })
    triggerReindex()
  }
  loadFiles()
}

const createFolder = async () => {
  if (!folderName.value.trim()) return
  try {
    await axios.post(`${API_BASE}/folders`, { dir: currentDir.value, name: folderName.value.trim() })
    folderName.value = ''
    newFolderOpen.value = false
    toast.add({ severity: 'success', summary: t('success'), detail: t('created'), life: 2200 })
    loadFiles()
  } catch (err) {
    toast.add({ severity: 'error', summary: t('error'), detail: err.response?.data?.error || err.message, life: 3500 })
  }
}

const startRename = (item) => {
  renameTarget.value = item
  renameName.value = item.name
  renameOpen.value = true
}

const renameItem = async () => {
  if (!renameTarget.value || !renameName.value.trim()) return
  try {
    await axios.post(`${API_BASE}/file/rename`, { path: renameTarget.value.path, name: renameName.value.trim() })
    renameOpen.value = false
    toast.add({ severity: 'success', summary: t('success'), detail: t('renamed'), life: 2200 })
    loadFiles()
  } catch (err) {
    toast.add({ severity: 'error', summary: t('error'), detail: err.response?.data?.error || err.message, life: 3500 })
  }
}

const copyOrMoveSelectedItem = async (operation) => {
  if (!selectedItem.value) return
  const from = selectedItem.value.path
  const to = joinPath(currentDir.value, baseName(from))
  if (from === to) {
    toast.add({ severity: 'warn', summary: t('error'), detail: t('same_destination'), life: 3500 })
    return
  }

  try {
    await axios.post(`${API_BASE}/file/${operation}`, { from, to })
    toast.add({ severity: 'success', summary: t('success'), detail: t(operation === 'copy' ? 'copied' : 'moved'), life: 2200 })
    if (operation === 'move') selectedItem.value = null
    triggerReindex()
    loadFiles()
  } catch (err) {
    toast.add({ severity: 'error', summary: t('error'), detail: err.response?.data?.error || err.message, life: 3500 })
  }
}

const copySelectedItem = () => copyOrMoveSelectedItem('copy')

const moveSelectedItem = () => copyOrMoveSelectedItem('move')

const deleteItem = (item) => {
  confirm.require({
    message: t('confirm_delete'),
    header: t('delete'),
    icon: 'pi pi-exclamation-triangle',
    acceptClass: 'p-button-danger',
    accept: async () => {
      try {
        await axios.delete(`${API_BASE}/file`, { params: { path: item.path } })
        toast.add({ severity: 'success', summary: t('success'), detail: t('deleted'), life: 2200 })
        if (selectedItem.value?.path === item.path) selectedItem.value = null
        loadFiles()
      } catch (err) {
        toast.add({ severity: 'error', summary: t('error'), detail: err.response?.data?.error || err.message, life: 3500 })
      }
    },
  })
}

const copyPath = async (path) => {
  await navigator.clipboard.writeText(path).catch(() => {})
  toast.add({ severity: 'success', summary: t('success'), detail: t('copied'), life: 1500 })
}

const downloadFile = (item) => {
  window.open(`${API_BASE}/file/content?path=${encodeURIComponent(item.path)}`, '_blank')
}

const locateFile = async (path, mode = 'highlight', sortParams = {}) => {
  const { data } = await axios.get(`${API_BASE}/locate`, {
    params: {
      path: decodeURIComponent(path),
      sortBy: sortParams.sortBy || sortBy.value,
      sortOrder: sortParams.sortOrder || sortOrder.value,
    },
  })
  currentDir.value = data.dir || '/'
  files.value = data.items || []
  pagination.value = data.pagination || pagination.value
  highlightedPath.value = data.file?.path || ''
  if (mode === 'preview' && data.file) selectedFile.value = data.file
  else if (mode === 'download' && data.file) {
    downloadFile(data.file)
    router.replace({ path: data.file.path, query: { ...route.query, mode: undefined } })
  } else selectedFile.value = null
}

const runSearch = () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(async () => {
    const rawQuery = searchQuery.value.trim()
    const tagMatches = rawQuery.match(/\[.*?\]/g) || []
    const cleanQuery = rawQuery.replace(/\[.*?\]/g, '').trim()
    let method = 'hybrid'
    let query = cleanQuery

    const hasSemantic = query.includes('/semantic')
    const hasKeywords = query.includes('/keywords')
    if (hasSemantic && !hasKeywords) method = 'vec'
    else if (hasKeywords && !hasSemantic) method = 'fts'

    query = query
      .replace(/\/semantic/g, '')
      .replace(/\/keywords/g, '')
      .replace(/\s+/g, ' ')
      .trim()

    if ((!query && (tagMatches.length === 0 || method === 'vec')) || !SEARCH_API_BASE) {
      searchResults.value = []
      return
    }
    try {
      const payload = { query, limit: 30, snippet_length: 400, snippet_margin: 40 }
      if (tagMatches.length) payload.tags = tagMatches
      const parts = currentDir.value.split('/').filter(Boolean)
      if (parts.length) payload.path_prefix = `/${parts[0]}`
      const { data } = await axios.post(`${SEARCH_API_BASE}/search/${method}`, payload)
      searchResults.value = (data.results || []).map((result, index) => ({
        item_key: result.hash || String(index),
        paths: result.paths || [],
        snippet: result.snippet || result.fts_snippet || result.vec_snippet || '',
      }))
    } catch {
      searchResults.value = []
    }
  }, 300)
}

const openSearchResult = (result) => {
  const path = result.paths?.[0]?.path
  if (!path) return
  searchOpen.value = false
  locateFile(path, 'preview')
}

const onSort = (event) => {
  sortBy.value = event.sortField || 'name'
  sortOrder.value = event.sortOrder === -1 ? 'desc' : 'asc'
  router.push({ path: route.path, query: { ...route.query, sortBy: sortBy.value, sortOrder: sortOrder.value } })
}

const onPage = (event) => loadFiles(event.page + 1)

const fileIcon = (item) => {
  if (item.isDir) return 'pi pi-folder file-folder'
  const ext = item.name.split('.').pop()?.toLowerCase()
  if (['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg'].includes(ext)) return 'pi pi-image file-image'
  if (['mp4', 'mov', 'mkv', 'webm'].includes(ext)) return 'pi pi-video file-video'
  if (['mp3', 'wav', 'flac', 'm4a'].includes(ext)) return 'pi pi-volume-up file-audio'
  if (['js', 'ts', 'vue', 'go', 'py', 'json', 'css', 'html'].includes(ext)) return 'pi pi-code file-code'
  if (['pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx'].includes(ext)) return 'pi pi-file-pdf file-doc'
  return 'pi pi-file file-generic'
}

const formatSize = (bytes) => {
  if (!bytes) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1)
  return `${(bytes / (1024 ** index)).toFixed(index === 0 ? 0 : 1)} ${units[index]}`
}

const formatDate = (date) => date ? new Date(date).toLocaleString() : ''

const onScroll = () => {
  const current = window.scrollY
  showMobileBreadcrumb.value = current < 24 || current < lastScrollY
  lastScrollY = current
}

watch(() => ({ path: route.path, query: { ...route.query } }), () => {
  const path = route.path || '/'
  sortBy.value = route.query.sortBy || 'name'
  sortOrder.value = route.query.sortOrder || 'asc'
  locateFile(path, route.query.mode, { sortBy: sortBy.value, sortOrder: sortOrder.value }).catch(() => {
    navigateTo('/')
  })
}, { immediate: true })

const closeViewer = () => {
  selectedFile.value = null
  router.push({ path: currentDir.value, query: { ...route.query, mode: undefined } })
}
watch(searchQuery, runSearch)

onMounted(() => window.addEventListener('scroll', onScroll, { passive: true }))
onUnmounted(() => {
  clearTimeout(selectTimer)
  window.removeEventListener('scroll', onScroll)
})
</script>

<style scoped>
.browser-card {
  overflow: hidden;
  border: 1px solid color-mix(in srgb, var(--p-surface-200) 76%, transparent);
  border-radius: 1.25rem;
  background: color-mix(in srgb, var(--p-surface-0) 82%, transparent);
  box-shadow: 0 24px 70px color-mix(in srgb, var(--p-surface-900) 14%, transparent);
  backdrop-filter: blur(18px);
}

.p-dark .browser-card {
  border-color: color-mix(in srgb, var(--p-surface-700) 60%, transparent);
  background: color-mix(in srgb, var(--p-surface-900) 78%, transparent);
}

.browser-toolbar {
  display: flex;
  align-items: center;
  gap: 1rem;
  padding: 1rem;
  border-bottom: 1px solid var(--p-surface-200);
}

.p-dark .browser-toolbar {
  border-color: var(--p-surface-700);
}

.path-breadcrumb {
  min-width: 0;
  flex: 1 1 auto;
  overflow-x: auto;
  border: 0;
  background: transparent;
  white-space: nowrap;
}

.search-box {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-width: 280px;
  padding: 0 0.75rem;
  border: 1px solid var(--p-surface-300);
  border-radius: 999px;
  background: var(--p-surface-0);
}

.p-dark .search-box {
  border-color: var(--p-surface-700);
  background: var(--p-surface-900);
}

.search-box input {
  width: 100%;
  border: 0;
  box-shadow: none;
}

.toolbar-actions,
.row-actions,
.sub-actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.sub-actions {
  justify-content: flex-end;
  padding: 0.5rem 1rem;
}

.mobile-path,
.mobile-search-button {
  display: none;
}

.name-cell {
  display: inline-flex;
  align-items: center;
  max-width: 100%;
  gap: 0.75rem;
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
}

.name-cell span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.name-cell.highlight {
  color: var(--p-primary-color);
  font-weight: 700;
}

:deep(.selected-row) {
  background: color-mix(in srgb, var(--p-primary-color) 12%, transparent) !important;
}

.selected-item {
  max-width: 18rem;
  overflow: hidden;
  color: var(--p-text-muted-color);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-folder { color: var(--p-amber-500); }
.file-image { color: var(--p-emerald-500); }
.file-video { color: var(--p-purple-500); }
.file-audio { color: var(--p-pink-500); }
.file-code { color: var(--p-sky-500); }
.file-doc { color: var(--p-red-500); }
.file-generic { color: var(--p-surface-500); }

.overlay-search {
  display: grid;
  gap: 1rem;
  min-height: 55vh;
}

.result-list {
  display: grid;
  align-content: start;
  gap: 0.75rem;
}

.result-item {
  display: grid;
  gap: 0.35rem;
  width: 100%;
  padding: 0.9rem 1rem;
  border: 1px solid var(--p-surface-200);
  border-radius: 0.85rem;
  background: var(--p-surface-0);
  color: inherit;
  text-align: left;
  cursor: pointer;
}

.p-dark .result-item {
  border-color: var(--p-surface-700);
  background: var(--p-surface-900);
}

.muted {
  color: var(--p-text-muted-color);
}

.small-dialog {
  width: min(92vw, 28rem);
}

.full-input {
  width: 100%;
}

@media (max-width: 760px) {
  .browser-card {
    border-radius: 1rem;
  }

  .browser-toolbar {
    flex-wrap: wrap;
    gap: 0.75rem;
  }

  .desktop-path,
  .desktop-search {
    display: none;
  }

  .mobile-path {
    position: sticky;
    top: 4rem;
    z-index: 5;
    display: block;
    padding: 0.5rem 0.75rem;
    background: color-mix(in srgb, var(--p-surface-0) 88%, transparent);
    transition: transform 0.18s ease, opacity 0.18s ease;
  }

  .p-dark .mobile-path {
    background: color-mix(in srgb, var(--p-surface-900) 88%, transparent);
  }

  .mobile-path.hidden {
    pointer-events: none;
    transform: translateY(-100%);
    opacity: 0;
  }

  .mobile-search-button {
    display: inline-flex;
  }

  .toolbar-actions {
    width: 100%;
    justify-content: flex-end;
  }

  .size-column,
  .date-column {
    display: none;
  }

  .row-actions {
    gap: 0.15rem;
  }
}
</style>
