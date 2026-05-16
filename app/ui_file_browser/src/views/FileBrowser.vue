<template>
  <div class="file-browser-view" @click="clearSelection">
    <Toolbar class="file-browser-toolbar">
      <template #start>
        <div class="path-toolbar-start">
          <Breadcrumb :model="breadcrumbItems" class="path-breadcrumb" />
          <Button
            icon="pi pi-clipboard"
            text
            rounded
            size="small"
            @click="copyPath(toAgentPath(currentDir))"
            v-tooltip="t('copy_path')"
            class="ml-1 text-surface-400 hover:text-primary-600"
          />
        </div>
      </template>

      <template #end>
        <div class="toolbar-actions">
          <div v-if="selectedItem || clipboardItem" class="toolbar-action-group selected-actions">
            <Button
              v-if="selectedItem && !selectedItem.isDir"
              icon="pi pi-download"
              severity="secondary"
              @click="downloadFile(selectedItem)"
              v-tooltip="t('download')"
            />
            <Button
              v-if="selectedItem && !selectedItem.isDir"
              icon="pi pi-copy"
              severity="secondary"
              @click="copySelectedItem"
              v-tooltip="t('copy')"
            />
            <Button
              v-if="selectedItem"
              icon="pi pi-file-export"
              severity="secondary"
              @click="cutSelectedItem"
              v-tooltip="t('cut')"
            />
            <Button
              v-if="selectedItem"
              icon="pi pi-pencil"
              severity="secondary"
              @click="startRename(selectedItem)"
              v-tooltip="t('rename')"
            />
            <Button
              v-if="selectedItem"
              icon="pi pi-trash"
              severity="danger"
              @click="deleteItem(selectedItem)"
              v-tooltip="t('delete')"
            />
            <Button
              v-if="clipboardItem && !selectedItem"
              icon="pi pi-clipboard"
              severity="primary"
              @click="pasteItem"
              v-tooltip="t('paste')"
            />
          </div>
          <div class="toolbar-action-group general-actions" :class="{ 'hide-on-mobile-selection': selectedItem || clipboardItem }">
            <Button :label="t('refresh')" icon="pi pi-refresh" severity="secondary" @click="handleRefresh" />
            <SplitButton :label="t('new')" icon="pi pi-plus" severity="secondary" :model="newOptions" @click="newFolderOpen = true" />
            <FileUpload mode="basic" name="file" multiple customUpload auto chooseIcon="pi pi-upload"
              :chooseButtonProps="{ severity: 'primary' }" :chooseLabel="t('upload')" @uploader="uploadFile" />
          </div>
        </div>
      </template>
    </Toolbar>

    <div v-if="isEmptyFolder" class="placeholder-container">
      <img :src="folderEmptyPlaceholder" :alt="t('empty')" class="placeholder-image" />
      <Button
        :label="t('go_up')"
        icon="pi pi-arrow-up"
        severity="secondary"
        :disabled="currentDir === '/'"
        @click="navigateTo(parentDir)"
      />
    </div>

    <div v-else class="table-container">
      <DataTable
      :value="tableFiles"
      :loading="loading"
      dataKey="path"
      responsiveLayout="scroll"
      class="file-table"
      :emptyMessage="t('empty')"
      :rowClass="rowClass"
      @row-click="queueSelectItem($event.data, $event.originalEvent)"
      @row-dblclick="openItemFromDoubleClick($event.data, $event.originalEvent)"
      @sort="onSort"
    >
      <Column field="name" style="width: 50%; min-width: 300px;">
        <template #header>
          <div class="cursor-pointer flex items-center gap-2 w-full font-bold select-none" @click="toggleSort('name')">
            <i :class="sortIcon('name')"></i>
            <span>{{ t('name') }}</span>
          </div>
        </template>
        <template #body="{ data }">
          <button class="name-cell" :class="{ highlight: data.path === highlightedPath }" @click.stop="queueSelectItem(data, $event)" @dblclick.stop="openItemFromDoubleClick(data, $event)">
            <component :is="fileIcon(data)" class="file-icon" :class="fileIconColor(data)" />
            <span>{{ data.name }}</span>
            <div v-if="tagsData[data.path]?.tags?.length" class="file-tags flex gap-1.5 ml-3 shrink-0 items-center">
              <div v-for="tag in tagsData[data.path].tags" :key="tag" class="px-2 py-0.5 text-xs rounded font-bold" :class="formatTagDisplay(tag).colorClass">
                {{ formatTagDisplay(tag).text }}
              </div>
            </div>
            <i
              v-if="tagsData[data.path]?.indexed_time"
              class="pi pi-book indexed-icon"
              v-tooltip.top="t('indexed_at', { date: new Date(tagsData[data.path].indexed_time).toLocaleString(undefined, { timeZoneName: 'short' }), interpolation: { escapeValue: false } })"
            />
          </button>
        </template>
      </Column>
      <Column field="size" class="size-column" style="min-width: 120px;">
        <template #header>
          <div class="cursor-pointer flex items-center gap-2 w-full font-bold select-none" @click="toggleSort('size')">
            <i :class="sortIcon('size')"></i>
            <span>{{ t('size') }}</span>
          </div>
        </template>
        <template #body="{ data }">{{ data.isDir ? '-' : formatSize(data.size) }}</template>
      </Column>
      <Column field="ctime" class="date-column" style="width: 15%; min-width: 140px;">
        <template #header>
          <div class="cursor-pointer flex items-center gap-2 w-full font-bold select-none" @click="toggleSort('ctime')">
            <i :class="sortIcon('ctime')"></i>
            <span>{{ t('created_at') }}</span>
            <Button
              type="button"
              :icon="useRelativeTime.ctime ? 'pi pi-calendar' : 'pi pi-clock'"
              @click.stop="toggleTimeFormat('ctime')"
              v-tooltip.top="t('toggle_time_format')"
              severity="secondary"
              text
              rounded
              style="width: 2rem; height: 2rem; padding: 0;"
            />
          </div>
        </template>
        <template #body="{ data }">{{ formatDate(data.ctime, 'ctime') }}</template>
      </Column>
      <Column field="mtime" class="date-column" style="width: 15%; min-width: 140px;">
        <template #header>
          <div class="cursor-pointer flex items-center gap-2 w-full font-bold select-none" @click="toggleSort('mtime')">
            <i :class="sortIcon('mtime')"></i>
            <span>{{ t('modified') }}</span>
            <Button
              type="button"
              :icon="useRelativeTime.mtime ? 'pi pi-calendar' : 'pi pi-clock'"
              @click.stop="toggleTimeFormat('mtime')"
              v-tooltip.top="t('toggle_time_format')"
              severity="secondary"
              text
              rounded
              style="width: 2rem; height: 2rem; padding: 0;"
            />
          </div>
        </template>
        <template #body="{ data }">{{ formatDate(data.mtime, 'mtime') }}</template>
      </Column>
    </DataTable>

    <Paginator
      v-if="pagination.totalPages > 1"
      :rows="pagination.limit"
      :totalRecords="pagination.totalItems"
      :first="(pagination.page - 1) * pagination.limit"
      @page="onPage"
    />
    </div>

    <Dialog v-model:visible="newFolderOpen" modal :header="t('new_folder')" class="small-dialog">
      <InputText v-model="folderName" class="full-input" :placeholder="t('folder_name')" @keyup.enter="createFolder" />
      <template #footer>
        <Button :label="t('cancel')" text @click="newFolderOpen = false" />
        <Button :label="t('create')" @click="createFolder" />
      </template>
    </Dialog>

    <Dialog v-model:visible="newFileOpen" modal :header="t('new_file')" class="small-dialog">
      <InputText v-model="fileName" class="full-input" :placeholder="t('file_name')" @keyup.enter="createFile" />
      <template #footer>
        <Button :label="t('cancel')" text @click="newFileOpen = false" />
        <Button :label="t('create')" @click="createFile" />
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

    <UploadStatusWindow
      v-if="uploadWindowVisible && uploadQueue.length"
      :uploads="recentUploads"
      @cancel="cancelUploadItem"
      @clear="clearFinishedUploads"
      @close="uploadWindowVisible = false"
      @remove="removeUploadItem"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useConfirm } from 'primevue/useconfirm'
import { useToast } from 'primevue/usetoast'
import { useRoute, useRouter } from 'vue-router'
import { useTranslation } from 'i18next-vue'
import axios from 'axios'
import {
  Code,
  File,
  FileMusic,
  FileText,
  FileType2,
  Film,
  Folder,
  FolderArchive,
  Image as ImageIcon,
  SquareM,
} from 'lucide-vue-next'
import Breadcrumb from 'primevue/breadcrumb'
import Button from 'primevue/button'
import SplitButton from 'primevue/splitbutton'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Dialog from 'primevue/dialog'
import FileUpload from 'primevue/fileupload'
import InputText from 'primevue/inputtext'
import Paginator from 'primevue/paginator'
import Toolbar from 'primevue/toolbar'
import Tooltip from 'primevue/tooltip'
import UploadStatusWindow from '../components/UploadStatusWindow.vue'
import ViewerModal from '../components/Viewers/ViewerModal.vue'
import folderEmptyPlaceholder from '../assets/folder-cute-empty.png'

import dayjs from 'dayjs'
import relativeTime from 'dayjs/plugin/relativeTime'
import 'dayjs/locale/zh-cn'
import 'dayjs/locale/fr'
import 'dayjs/locale/ja'

dayjs.extend(relativeTime)

const vTooltip = Tooltip

const { t, i18next } = useTranslation()

watch(() => i18next?.language, (lang) => {
  if (lang === 'zh') dayjs.locale('zh-cn')
  else if (lang === 'fr') dayjs.locale('fr')
  else if (lang === 'ja') dayjs.locale('ja')
  else dayjs.locale('en')
}, { immediate: true })

const route = useRoute()
const router = useRouter()
const toast = useToast()
const confirm = useConfirm()

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || '/file-api'
const API_BASE = `${BACKEND_URL}/api`
const SEARCH_API_BASE = import.meta.env.VITE_SEARCH_API_URL
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const AGENT_WORKTREES_ROOT = '/worktrees'

const mockDir = '/worktrees/tree1/project'

const mockFiles = [
  { name: 'Documents', isDir: true, size: null, ctime: '2022-03-14T08:15:00Z', mtime: '2023-10-24T10:30:00Z', tags: [] },
  { name: 'Images', isDir: true, size: null, ctime: '2023-01-20T11:45:00Z', mtime: '2024-02-12T09:20:00Z', tags: [] },
  { name: 'report.pdf', isDir: false, size: 1048576, ctime: '2023-10-22T09:15:00Z', mtime: '2023-10-26T09:15:00Z' },
  { name: 'profile.png', isDir: false, size: 524288, ctime: '2024-04-01T14:20:00Z', mtime: new Date().toISOString(), tags: [] },
  { name: 'data.csv', isDir: false, size: 2048, ctime: '2021-11-11T16:00:00Z', mtime: '2022-12-05T16:00:00Z', tags: ['[archive]'] },
  { name: 'script.js', isDir: false, size: 4096, ctime: '2024-05-15T08:00:00Z', mtime: new Date(Date.now() - 3600000).toISOString() },
  { name: 'notes.txt', isDir: false, size: 1024, ctime: '2024-05-20T13:10:00Z', mtime: new Date(Date.now() - 86400000).toISOString(), tags: [] }
].map(f => ({ ...f, path: `${mockDir}/${f.name}` }))

const mockTagsData = {
  [`${mockDir}/report.pdf`]: {
    tags: ['[confidential]'],
    indexed_time: '2024-04-21T10:24:00Z',
  },
  [`${mockDir}/data.csv`]: {
    tags: ['[archive]'],
  },
  [`${mockDir}/script.js`]: {
    tags: ['[code]'],
    indexed_time: new Date(Date.now() - 1800000).toISOString(),
  },
}

const mockUploadQueue = [
  { id: 'mock-upload-1', name: 'quarterly-report.pdf', progress: 100, status: 'success', errorMsg: '' },
  { id: 'mock-upload-2', name: 'archive.zip', progress: 64, status: 'uploading', errorMsg: '' },
  { id: 'mock-upload-3', name: 'raw-footage.mov', progress: 0, status: 'pending', errorMsg: '' },
  { id: 'mock-upload-4', name: 'oversized-dataset.csv', progress: 100, status: 'error', errorMsg: 'File too large' },
  { id: 'mock-upload-5', name: 'cancelled-notes.txt', progress: 100, status: 'cancelled', errorMsg: 'Upload cancelled' },
]

const currentDir = ref(isLayoutDebug ? mockDir : '/')
//const files = ref([]) /* DEBUG placeholder container */
const files = ref(isLayoutDebug ? mockFiles.slice(0, 5) : [])
const tagsData = ref(isLayoutDebug ? mockTagsData : {})
const loading = ref(false)
const selectedFile = ref(null)
const selectedItem = ref(null)
const clipboardItem = ref(null)
const uploadQueue = ref(isLayoutDebug ? mockUploadQueue : [])
const uploadWindowVisible = ref(isLayoutDebug)
const isUploading = ref(false)
const highlightedPath = ref('')
const pagination = ref(isLayoutDebug ? { page: 1, limit: 5, totalItems: mockFiles.length, totalPages: Math.ceil(mockFiles.length / 5) } : { page: 1, limit: 10, totalItems: 0, totalPages: 1 })
const sortBy = ref('name')
const sortOrder = ref('asc')
const newFolderOpen = ref(false)
const folderName = ref('')
const newFileOpen = ref(false)
const fileName = ref('')
const renameOpen = ref(false)
const renameTarget = ref(null)
const renameName = ref('')
let selectTimer

const toAgentPath = (path) => path === '/' ? AGENT_WORKTREES_ROOT : `${AGENT_WORKTREES_ROOT}${path}`

const breadcrumbItems = computed(() => {
  const parts = currentDir.value.split('/').filter(Boolean)
  return [
    {
      label: AGENT_WORKTREES_ROOT.slice(1),
      command: () => navigateTo('/'),
    },
    ...parts.map((part, index) => ({
      label: part,
      command: () => navigateTo('/' + parts.slice(0, index + 1).join('/')),
    }))
  ]
})

const newOptions = computed(() => [
  { label: t('folder'), icon: 'pi pi-folder', command: () => { newFolderOpen.value = true } },
  { label: t('text_file'), icon: 'pi pi-file', command: () => { newFileOpen.value = true } }
])

const parentDir = computed(() => {
  const parts = currentDir.value.split('/').filter(Boolean)
  parts.pop()
  return parts.length ? `/${parts.join('/')}` : '/'
})

const tableFiles = computed(() => {
  if (currentDir.value === '/') return files.value
  return [
    {
      name: '..',
      path: parentDir.value,
      isDir: true,
      isParentDir: true,
    },
    ...files.value,
  ]
})

const selectableFiles = computed(() => files.value.filter((file) => !file.isDir))
const selectedIndex = computed(() => selectableFiles.value.findIndex((file) => file.path === selectedFile.value?.path))
const hasNext = computed(() => selectedIndex.value >= 0 && (selectedIndex.value < selectableFiles.value.length - 1 || pagination.value.page < pagination.value.totalPages))
const hasPrev = computed(() => selectedIndex.value > 0 || pagination.value.page > 1)
const recentUploads = computed(() => uploadQueue.value.slice(-10))
const isEmptyFolder = computed(() => !loading.value && files.value.length === 0)

const navigateTo = (dir) => {
  clearSelection()
  router.push({ path: dir === '/' ? '/' : dir, query: route.query })
}

const baseName = (filePath) => filePath.split('/').filter(Boolean).at(-1) || ''

const joinPath = (dir, name) => `${dir === '/' ? '' : dir}/${name}`.replace(/\/+/g, '/') || '/'

const errCode2Msg = (err) => {
  const code = err.response?.data?.code
  if (code) {
    const translated = t(`errors.${code}`)
    if (translated && translated !== `errors.${code}`) return translated
  }
  return err.response?.data?.error || err.message
}

const clearSelection = () => {
  selectedItem.value = null
}

const isCoarsePointer = () => window.matchMedia?.('(pointer: coarse)').matches

const selectItem = (item) => {
  if (selectedItem.value && selectedItem.value.path === item.path) {
    if (isCoarsePointer()) {
      openItem(item)
      return
    }

    selectedItem.value = null
  } else {
    selectedItem.value = item
  }
}

const queueSelectItem = (data, event) => {
  if (event) event.stopPropagation()
  if (data.isParentDir) {
    clearTimeout(selectTimer)
    openItem(data)
    return
  }

  clearTimeout(selectTimer)
  selectTimer = setTimeout(() => selectItem(data), 220)
}

const openItemFromDoubleClick = (data, event) => {
  if (event) event.stopPropagation()
  clearTimeout(selectTimer)
  openItem(data)
}

const rowClass = (item) => ({
  'selected-row': item.path === selectedItem.value?.path,
})

const fetchTags = async (fileList) => {
  if (!fileList.length) {
    tagsData.value = {}
    return
  }

  if (isLayoutDebug) {
    tagsData.value = Object.fromEntries(fileList
      .filter((file) => mockTagsData[file.path])
      .map((file) => [file.path, mockTagsData[file.path]]))
    return
  }

  if (!SEARCH_API_BASE) return

  try {
    const { data } = await axios.post(`${SEARCH_API_BASE}/tags/lookup`, { paths: fileList.map((file) => file.path) })
    tagsData.value = data.path_tags || {}
  } catch {
    tagsData.value = {}
  }
}

const loadFiles = async (page = pagination.value.page || 1) => {
  if (isLayoutDebug) {
    const limit = 5
    const start = (page - 1) * limit
    files.value = mockFiles.slice(start, start + limit)
    pagination.value = { page, limit, totalItems: mockFiles.length, totalPages: Math.ceil(mockFiles.length / limit) }
    fetchTags(files.value)
    return
  }
  loading.value = true
  try {
    const { data } = await axios.get(`${API_BASE}/files`, { params: { dir: currentDir.value, page, sortBy: sortBy.value, sortOrder: sortOrder.value } })
    files.value = data.items || []
    pagination.value = data.pagination || pagination.value
    fetchTags(files.value)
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
  if (isLayoutDebug) {
    if (item.isDir) currentDir.value = item.path
    else selectedFile.value = item
    return
  }

  if (item.isDir) navigateTo(item.path)
  else router.push({ path: item.path, query: { ...route.query, mode: 'preview' } })
}

const previewFile = (item) => {
  if (isLayoutDebug) {
    if (!item.isDir) selectedFile.value = item
    return
  }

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

const processUploadQueue = async () => {
  if (isUploading.value) return
  isUploading.value = true

  for (const item of uploadQueue.value) {
    if (item.status !== 'pending') continue

    item.status = 'uploading'
    item.abortController = new AbortController()
    const form = new FormData()
    form.append('file', item.file)

    try {
      await axios.post(`${API_BASE}/upload`, form, {
        params: { dir: item.dir },
        headers: { 'Content-Type': 'multipart/form-data' },
        signal: item.abortController.signal,
        onUploadProgress: (event) => {
          if (event.total) item.progress = Math.round((event.loaded * 100) / event.total)
        },
      })
      item.status = 'success'
      item.progress = 100
      triggerReindex()
    } catch (err) {
      item.status = axios.isCancel(err) ? 'cancelled' : 'error'
      item.errorMsg = axios.isCancel(err)
        ? t('upload_cancelled')
        : err.response?.data?.error || err.message || t('upload_failed')
    }
  }

  isUploading.value = false
  loadFiles()
}

const uploadFile = ({ files: selected }) => {
  const filesToUpload = Array.from(selected || [])
  if (!filesToUpload.length) return
  if (filesToUpload.length > 5) {
    toast.add({ severity: 'warn', summary: t('upload'), detail: t('max_upload_files'), life: 3500 })
    filesToUpload.splice(5)
  }

  uploadQueue.value.push(...filesToUpload.map((file) => ({
    id: `${Date.now()}-${globalThis.crypto?.randomUUID?.() || Math.random()}`,
    file,
    name: file.name,
    dir: currentDir.value,
    progress: 0,
    status: 'pending',
    errorMsg: '',
    abortController: null,
  })))
  uploadWindowVisible.value = true
  processUploadQueue()
}

const cancelUploadItem = (id) => {
  const item = uploadQueue.value.find((upload) => upload.id === id)
  if (!item) return
  if (item.status === 'uploading' && item.abortController) item.abortController.abort()
  else if (item.status === 'pending') {
    item.status = 'cancelled'
    item.errorMsg = t('upload_cancelled')
  }
}

const removeUploadItem = (id) => {
  uploadQueue.value = uploadQueue.value.filter((item) => item.id !== id)
}

const clearFinishedUploads = () => {
  uploadQueue.value = uploadQueue.value.filter((item) => item.status === 'pending' || item.status === 'uploading')
  if (!uploadQueue.value.length) uploadWindowVisible.value = false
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
    toast.add({ severity: 'error', summary: t('error'), detail: errCode2Msg(err), life: 3500 })
  }
}

const createFile = async () => {
  if (!fileName.value.trim()) return
  try {
    const filePath = joinPath(currentDir.value, fileName.value.trim())
    await axios.put(`${API_BASE}/file/content?path=${encodeURIComponent(filePath)}`, '', {
      headers: { 'Content-Type': 'text/plain' }
    })
    fileName.value = ''
    newFileOpen.value = false
    toast.add({ severity: 'success', summary: t('success'), detail: t('created'), life: 2200 })
    loadFiles()
  } catch (err) {
    toast.add({ severity: 'error', summary: t('error'), detail: errCode2Msg(err), life: 3500 })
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
    toast.add({ severity: 'error', summary: t('error'), detail: errCode2Msg(err), life: 3500 })
  }
}

const copySelectedItem = () => {
  if (!selectedItem.value) return
  clipboardItem.value = { operation: 'copy', item: selectedItem.value }
  toast.add({ severity: 'success', summary: t('success'), detail: t('copied'), life: 1500 })
}

const cutSelectedItem = () => {
  if (!selectedItem.value) return
  clipboardItem.value = { operation: 'move', item: selectedItem.value }
  toast.add({ severity: 'success', summary: t('success'), detail: t('cut'), life: 1500 })
}

const pasteItem = async () => {
  if (!clipboardItem.value) return

  const { operation, item } = clipboardItem.value
  const targetDir = selectedItem.value?.isDir ? selectedItem.value.path : currentDir.value
  const from = item.path
  const to = joinPath(targetDir, baseName(from))
  if (from === to) {
    toast.add({ severity: 'warn', summary: t('error'), detail: t('same_destination'), life: 3500 })
    return
  }

  try {
    await axios.post(`${API_BASE}/file/${operation}`, { from, to })
    toast.add({ severity: 'success', summary: t('success'), detail: t(operation === 'copy' ? 'copied' : 'moved'), life: 2200 })
    if (operation === 'move') clipboardItem.value = null
    selectedItem.value = null
    triggerReindex()
    loadFiles()
  } catch (err) {
    toast.add({ severity: 'error', summary: t('error'), detail: errCode2Msg(err), life: 3500 })
  }
}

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
        if (clipboardItem.value?.item.path === item.path) clipboardItem.value = null
        loadFiles()
      } catch (err) {
        toast.add({ severity: 'error', summary: t('error'), detail: errCode2Msg(err), life: 3500 })
      }
    },
  })
}

const copyPath = async (path) => {
  try {
    if (navigator?.clipboard?.writeText) {
      await navigator.clipboard.writeText(path)
    } else {
      const ta = document.createElement('textarea')
      ta.value = path
      document.body.appendChild(ta)
      ta.select()
      document.execCommand('copy')
      document.body.removeChild(ta)
    }
    toast.add({ severity: 'success', summary: t('success'), detail: t('copied'), life: 1500 })
  } catch (err) {
    toast.add({ severity: 'error', summary: t('error'), detail: err.message || 'Failed to copy', life: 1500 })
  }
}

const downloadFile = (item) => {
  window.open(`${API_BASE}/file/content?path=${encodeURIComponent(item.path)}`, '_blank')
}

const locateFile = async (path, mode = 'highlight', sortParams = {}) => {
  if (isLayoutDebug) {
    files.value = mockFiles.slice(0, 5)
    pagination.value = { page: 1, limit: 5, totalItems: mockFiles.length, totalPages: Math.ceil(mockFiles.length / 5) }

    const found = mockFiles.find(f => f.path === path)
    if (found) {
      highlightedPath.value = found.path
      if (mode === 'preview' && !found.isDir) selectedFile.value = found
    }
    fetchTags(files.value)
    return
  }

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
  fetchTags(files.value)
  highlightedPath.value = data.file?.path || ''
  if (mode === 'preview' && data.file) selectedFile.value = data.file
  else if (mode === 'download' && data.file) {
    downloadFile(data.file)
    router.replace({ path: data.file.path, query: { ...route.query, mode: undefined } })
  } else selectedFile.value = null
}

const onSort = (event) => {
  sortBy.value = event.sortField || 'name'
  sortOrder.value = event.sortOrder === -1 ? 'desc' : 'asc'
  router.push({ path: route.path, query: { ...route.query, sortBy: sortBy.value, sortOrder: sortOrder.value } })
}

const toggleSort = (field) => {
  if (sortBy.value === field) {
    sortOrder.value = sortOrder.value === 'asc' ? 'desc' : 'asc'
  } else {
    sortBy.value = field
    sortOrder.value = 'asc'
  }
  router.push({ path: route.path, query: { ...route.query, sortBy: sortBy.value, sortOrder: sortOrder.value } })
}

const sortIcon = (field) => {
  if (sortBy.value !== field) return 'pi pi-sort text-surface-400'
  return sortOrder.value === 'asc' ? 'pi pi-sort-amount-up-alt text-primary-500' : 'pi pi-sort-amount-down text-primary-500'
}

const onPage = (event) => loadFiles(event.page + 1)

const fileIcon = (item) => {
  if (item.isDir) return Folder
  const ext = item.name.split('.').pop()?.toLowerCase()
  if (['js', 'ts', 'py', 'html', 'css', 'json', 'yaml', 'yml', 'ini', 'config', 'cfg', 'toml', 'env', 'sh', 'bash', 'xml', 'sql', 'dockerfile', 'makefile', 'log', 'csv', 'rs', 'rb', 'php', 'java', 'c', 'cpp', 'h', 'hpp', 'swift', 'kt', 'r', 'lua', 'pl', 'ex', 'exs', 'zig', 'nim', 'conf', 'properties', 'go', 'vue'].includes(ext)) return Code
  if (['jpg', 'png', 'gif', 'jpeg', 'webp', 'svg'].includes(ext)) return ImageIcon
  if (['mp4', 'm4v', 'mov', 'webm', 'ogg', 'ogv', 'mkv', 'avi', 'wmv', 'flv', 'mpeg', 'mpg', '3gp', '3g2', 'ts', 'm2ts', 'mts'].includes(ext)) return Film
  if (['mp3', 'wav', 'flac', 'aac', 'm4a'].includes(ext)) return FileMusic
  if (['zip', 'rar', 'tar', 'gz', 'tgz', 'bz2', 'tbz', 'tbz2', 'xz', 'txz', '7z', 'zst', 'br', 'lz', 'lz4', 'lzma', 'cab', 'iso', 'dmg'].includes(ext)) return FolderArchive
  if (ext === 'md') return SquareM
  if (ext === 'txt') return FileType2
  if (['pdf', 'docx', 'doc', 'xlsx', 'xls', 'pptx', 'ppt'].includes(ext)) return FileText
  return File
}

const fileIconColor = (item) => {
  const icon = fileIcon(item)
  if (icon === Folder) return 'file-folder'
  if (icon === Code) return 'file-code'
  if (icon === ImageIcon) return 'file-image'
  if (icon === Film) return 'file-video'
  if (icon === FileMusic) return 'file-audio'
  if (icon === FolderArchive) return 'file-archive'
  if (icon === SquareM) return 'file-markdown'
  if (icon === FileType2) return 'file-text'

  if (icon === FileText) {
    const ext = item.name.split('.').pop()?.toLowerCase()
    if (ext === 'pdf') return 'file-pdf'
    if (['docx', 'doc'].includes(ext)) return 'file-word'
    if (['xlsx', 'xls'].includes(ext)) return 'file-sheet'
    if (['pptx', 'ppt'].includes(ext)) return 'file-slide'
  }

  return 'file-generic'
}

const formatSize = (bytes) => {
  if (!bytes) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1)
  return `${(bytes / (1024 ** index)).toFixed(index === 0 ? 0 : 1)} ${units[index]}`
}

const useRelativeTime = ref({
  ctime: false,
  mtime: false
})

const toggleTimeFormat = (column) => {
  useRelativeTime.value[column] = !useRelativeTime.value[column]
}

const formatDate = (date, column) => {
  if (!date) return ''
  const _lang = i18next.language // Accessing i18next.language triggers reactivity on language change
  return !useRelativeTime.value[column] ? dayjs(date).fromNow() : new Date(date).toLocaleString(i18next.language)
}

const tagColors = [
  'bg-blue-100 text-blue-700',
  'bg-indigo-100 text-indigo-700',
  'bg-purple-100 text-purple-700',
  'bg-pink-100 text-pink-700',
  'bg-rose-100 text-rose-700',
  'bg-orange-100 text-orange-700',
  'bg-amber-100 text-amber-800',
  'bg-yellow-100 text-yellow-800',
  'bg-lime-100 text-lime-800',
  'bg-green-100 text-green-700',
  'bg-emerald-100 text-emerald-700',
  'bg-teal-100 text-teal-700',
  'bg-cyan-100 text-cyan-700',
  'bg-sky-100 text-sky-700'
]

const formatTagDisplay = (rawTag) => {
  const text = rawTag.replace(/^\[|\]$/g, '')
  let hash = 0
  for (let i = 0; i < text.length; i++) {
    hash = text.charCodeAt(i) + ((hash << 5) - hash)
  }
  const colorClass = tagColors[Math.abs(hash) % tagColors.length]
  return { text, colorClass }
}

watch(() => ({ path: route.path, query: { ...route.query } }), () => {
  if (isLayoutDebug) return // In layout debug, we bypass router interference

  const path = route.path || '/'
  sortBy.value = route.query.sortBy || 'name'
  sortOrder.value = route.query.sortOrder || 'asc'
  locateFile(path, route.query.mode, { sortBy: sortBy.value, sortOrder: sortOrder.value }).catch(() => {
    navigateTo('/')
  })
}, { immediate: true })

const closeViewer = () => {
  selectedFile.value = null
  if (isLayoutDebug) return

  router.push({ path: currentDir.value, query: { ...route.query, mode: undefined } })
}

onMounted(() => {
  if (isLayoutDebug && route.query.mode === 'preview') {
    selectedFile.value = selectableFiles.value[0] || null
  }
})
onUnmounted(() => {
  clearTimeout(selectTimer)
})
</script>

<style scoped>
.file-browser-view {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.file-browser-toolbar {
  border-radius: 0.5rem;
}

.file-browser-toolbar :deep(.p-toolbar-start) {
  min-width: 0;
}

.table-container {
  width: 100%;
  overflow: hidden;
  border-radius: 0.5rem;
  background: var(--p-content-background, var(--p-surface-0));
  box-shadow: 0 4px 12px color-mix(in srgb, var(--p-surface-900) 10%, transparent);
}

.p-dark .table-container {
  background: var(--p-content-background, var(--p-surface-900));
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

.p-dark .placeholder-container {
  background: var(--p-surface-900);
  border-color: var(--p-surface-600);
}

.placeholder-image {
  max-width: 520px;
  width: 100%;
  height: auto;
  object-fit: contain;
  opacity: 0.3;
}

.path-breadcrumb {
  min-width: 0;
  flex: 1 1 auto;
  max-width: 100%;
  overflow-x: auto;
  border: 0;
  background: transparent;
  white-space: nowrap;
  padding: 0;
}

.path-toolbar-start {
  display: flex;
  align-items: center;
  min-width: 0;
  max-width: 100%;
}

.path-breadcrumb :deep(.p-breadcrumb-list) {
  flex-wrap: nowrap;
}

.row-actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.toolbar-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 0.5rem;
}

.toolbar-action-group {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.name-cell {
  display: inline-flex;
  align-items: center;
  width: 100%;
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

.indexed-icon {
  margin-left: auto;
  color: var(--p-text-muted-color);
  font-size: 0.9rem;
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

.file-icon {
  flex-shrink: 0;
  width: 1.1rem;
  height: 1.1rem;
  stroke-width: 2.2;
}

.file-folder { color: var(--p-blue-500); }
.file-code { color: var(--p-yellow-500); }
.file-image { color: var(--p-pink-500); }
.file-video { color: var(--p-purple-500); }
.file-audio { color: var(--p-emerald-500); }
.file-archive { color: var(--p-amber-600); }
.file-markdown { color: var(--p-slate-600); }
.file-text { color: var(--p-sky-500); }
.file-pdf { color: var(--p-red-500); }
.file-word { color: var(--p-blue-600); }
.file-sheet { color: var(--p-green-600); }
.file-slide { color: var(--p-orange-500); }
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
  .table-container {
    border-radius: 1rem;
  }

  .file-browser-toolbar {
    flex-wrap: wrap;
    gap: 0.75rem;
  }

  .toolbar-actions {
    width: 100%;
    justify-content: flex-end;
  }

  .hide-on-mobile-selection {
    display: none;
  }

  .size-column,
  .date-column {
    display: none;
  }

  .row-actions {
    gap: 0.15rem;
  }

  .placeholder-image {
    max-width: 200px;
  }

  .placeholder-container {
    padding: 6rem 1rem;
  }
}
</style>
