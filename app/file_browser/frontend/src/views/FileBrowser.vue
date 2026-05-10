<script setup>
import { ref, computed, watch, onMounted } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import axios from 'axios';
import {
  Cloud, Folder, File, Code, Image as ImageIcon, Film, FileText,
  ChevronRight, ChevronLeft, UploadCloud, FileMusic, FileType2,
  ClipboardCopy, Check, ArrowUp, ArrowDown, X, CheckCircle, AlertCircle,
  Search, RefreshCw, MoreVertical, SquareM, FolderArchive
} from 'lucide-vue-next';
import ViewerModal from '../components/Viewers/ViewerModal.vue';

const route = useRoute();
const router = useRouter();

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL;
const API_BASE = `${BACKEND_URL}/api`;
const SEARCH_API_BASE = import.meta.env.VITE_SEARCH_API_URL;

const tagsData = ref({});

const searchQuery = ref('');
const isSearchFocused = ref(false);
const mockSearchResults = ref([
  {
    item_key: '1',
    paths: [
      { path: '/archive/docs/document_v1.pdf', tags: [] },
      { path: '/tmp/docs/document_v1.pdf', tags: ['[temp]'] }
    ],
    snippet: '...the updated quarterly projections for the upcoming fiscal year...'
  },
  {
    item_key: '2',
    paths: [{ path: '/finance/Q3_Report.xlsx', tags: ['[finance]', '[confidential]'] }],
    snippet: '...financial overview for Q3 showing increased revenue margins...'
  },
  {
    item_key: '3',
    paths: [{ path: '/designs/project_assets', tags: ['[design]'] }],
    snippet: ''
  },
  {
    item_key: '4',
    paths: [{ path: '/marketing/campaign_2024.pdf', tags: ['[marketing]'] }],
    snippet: '...the strategic marketing plan for the upcoming 2024 campaign highlighting key demographics...'
  },
  {
    item_key: '5',
    paths: [{ path: '/dev/src/app.js', tags: ['[code]'] }],
    snippet: '...function initApp() { console.log("Starting application..."); }...'
  },
  {
    item_key: '6',
    paths: [
      { path: '/dev/src/utils.js', tags: ['[code]'] },
      { path: '/backup/utils_v1.js', tags: ['[code]', '[backup]'] }
    ],
    snippet: '...export const formatData = (data) => { return data.trim(); }...'
  }
]);

const uiLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true';
const searchResults = ref([]);
const isSearchLoading = ref(false);
const searchPage = ref(1);
const searchPageSize = uiLayoutDebug ? 3 : 5;

const paginatedSearchResults = computed(() => {
  const sourceList = uiLayoutDebug ? mockSearchResults.value : searchResults.value;
  if (!sourceList.length) return [];

  const start = (searchPage.value - 1) * searchPageSize;
  const end = start + searchPageSize;
  const results = sourceList.slice(start, end);

  // Pad with nulls to maintain fixed height
  while (results.length < searchPageSize) {
    results.push(null);
  }
  return results;
});

const searchTotalPages = computed(() => {
  const sourceList = uiLayoutDebug ? mockSearchResults.value : searchResults.value;
  return Math.ceil(sourceList.length / searchPageSize);
});

const debouncedSearch = (() => {
  let timeoutId;
  let lastPayloadStr = '';

  return (force = false) => {
    clearTimeout(timeoutId);
    timeoutId = setTimeout(async () => {
      let rawQuery = searchQuery.value.trim();
      const tagMatches = rawQuery.match(/\[.*?\]/g) || [];
      const cleanQuery = rawQuery.replace(/\[.*?\]/g, '').trim();

      let method = 'hybrid';
      let finalQuery = cleanQuery;

      const hasSemantic = finalQuery.includes('/semantic');
      const hasKeywords = finalQuery.includes('/keywords');

      if (hasSemantic && !hasKeywords) {
        method = 'vec';
      } else if (hasKeywords && !hasSemantic) {
        method = 'fts';
      }

      finalQuery = finalQuery
        .replace(/\/semantic/g, '')
        .replace(/\/keywords/g, '')
        .replace(/\s+/g, ' ')
        .trim();

      if (!finalQuery && (tagMatches.length === 0 || method === 'vec')) {
        searchResults.value = [];
        isSearchLoading.value = false;
        lastPayloadStr = '';
        return;
      }

      const payload = {
        query: finalQuery,
        limit: 30,
        snippet_length: 400,
        snippet_margin: 40
      };

      if (tagMatches.length > 0) {
        payload.tags = tagMatches;
      }

      const parts = currentDir.value.split('/').filter(Boolean);
      if (parts.length > 0) {
        payload.path_prefix = `/${parts[0]}`;
      }

      // Include method in the payload string for cache invalidation
      const payloadStr = JSON.stringify({ method, payload });
      if (payloadStr === lastPayloadStr && !force) {
        isSearchLoading.value = false;
        return;
      }
      lastPayloadStr = payloadStr;
      isSearchLoading.value = true;

      try {
        const res = await axios.post(`${SEARCH_API_BASE}/search/${method}`, payload);
        searchResults.value = (res.data.results || []).map((r, i) => ({
          item_key: r.hash || String(i),
          paths: r.paths || [],
          snippet: r.snippet || r.fts_snippet || r.vec_snippet || ''
        }));
      } catch (err) {
        console.error('Search failed', err);
        searchResults.value = [];
      } finally {
        isSearchLoading.value = false;
      }
    }, 300);
  };
})();

watch(searchQuery, () => {
  searchPage.value = 1;
  if (!uiLayoutDebug) {
    debouncedSearch();
  }
});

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
  'bg-sky-100 text-sky-700',
];

const handleResultClick = (result) => {
  if (!result || !result.paths || result.paths.length === 0) return;
  isSearchFocused.value = false;
  // Automatically jump to the first path in the matched document
  locateFile(result.paths[0].path, 'preview');
};

const insertToSearch = (text) => {
  searchQuery.value = text + (searchQuery.value ? ' ' + searchQuery.value : '');
};

const formatTagDisplay = (rawTag) => {
  const text = rawTag.replace(/^\[|\]$/g, '');
  let hash = 0;
  for (let i = 0; i < text.length; i++) {
    hash = text.charCodeAt(i) + ((hash << 5) - hash);
  }
  const colorClass = tagColors[Math.abs(hash) % tagColors.length];
  return { text, colorClass };
};

const formatIndexStatus = (path) => {
  const time = tagsData.value[path]?.indexed_time;
  if (!time) return '';
  return new Date(time).toLocaleString(undefined, { timeZoneName: 'short' });
};

const fetchTags = async (fileList) => {
  const paths = fileList.map(f => f.path);
  if (paths.length === 0) {
    tagsData.value = {};
    return;
  }
  try {
    const res = await axios.post(`${SEARCH_API_BASE}/tags/lookup`, { paths });
    tagsData.value = res.data.path_tags || {};
  } catch (error) {
    console.error('Failed to fetch tags:', error);
    tagsData.value = {};
  }
};

const currentDir = ref('/');
const files = ref([]);
const loading = ref(false);
const selectedFile = ref(null);
const highlightedFile = ref(null);
const fileInput = ref(null);
const copied = ref(false);
const sortBy = ref('name');
const sortOrder = ref('asc');

const DEFAULT_PAGINATION = { page: 1, limit: 10, totalItems: 0, totalPages: 1 };
const pagination = ref({ ...DEFAULT_PAGINATION });

const uploadQueue = ref([]);
const isUploading = ref(false);

const INDEX_PROGRESS_LIMIT = 5;
const indexProgress = ref(null);
let progressTimeoutId = null;

const triggerReindex = async () => {
  if (uiLayoutDebug) return;
  try {
    const worktree = currentDir.value.split('/').filter(Boolean)[0];
    const indexUrl = worktree
      ? `${SEARCH_API_BASE}/index/${encodeURIComponent(worktree)}`
      : `${SEARCH_API_BASE}/index`;
    const res = await axios.post(indexUrl);
    const prog = res.data.progress;
    if (prog && (prog.index_buffer?.length > 0 || prog.scan_buffer_size > 0)) {
      indexProgress.value = prog;
      if (progressTimeoutId) clearTimeout(progressTimeoutId);
      progressTimeoutId = setTimeout(() => {
        indexProgress.value = null;
      }, 5000);
    }
  } catch (err) {
    console.error('Failed to trigger re-index:', err);
  }
};

const handleRefresh = () => {
  fetchFiles(currentDir.value, pagination.value.page);
  triggerReindex();
};

const processUploadQueue = async () => {
  if (isUploading.value) return;
  isUploading.value = true;

  for (let i = 0; i < uploadQueue.value.length; i++) {
    const item = uploadQueue.value[i];
    if (item.status !== 'pending') continue;

    item.status = 'uploading';
    item.abortController = new AbortController();
    const formData = new FormData();
    formData.append('file', item.file);

    try {
      await axios.post(`${API_BASE}/upload`, formData, {
        params: { dir: currentDir.value },
        headers: { 'Content-Type': 'multipart/form-data' },
        signal: item.abortController.signal,
        onUploadProgress: (progressEvent) => {
          if (progressEvent.total) {
            item.progress = Math.round((progressEvent.loaded * 100) / progressEvent.total);
          }
        }
      });
      item.status = 'success';
      item.progress = 100;

      /* trigger local search reindex */
      triggerReindex();

    } catch (error) {
      if (axios.isCancel(error)) {
        item.status = 'cancelled';
        item.errorMsg = 'Upload cancelled';
      } else {
        console.error('Upload failed for', item.name, error);
        item.status = 'error';
        item.errorMsg = error.response?.data?.error || error.message || 'Upload failed';
      }
    }
  }

  isUploading.value = false;
  fetchFiles(currentDir.value, pagination.value.page);
};

const cancelUploadItem = (id) => {
  const item = uploadQueue.value.find(i => i.id === id);
  if (item) {
    if (item.status === 'uploading' && item.abortController) {
      item.abortController.abort();
    } else if (item.status === 'pending') {
      item.status = 'cancelled';
      item.errorMsg = 'Upload cancelled';
    }
  }
};

const removeUploadItem = (id) => {
  const index = uploadQueue.value.findIndex(item => item.id === id);
  if (index !== -1) uploadQueue.value.splice(index, 1);
};

const recentUploads = computed(() => uploadQueue.value.slice(-10));

// Navigation for ViewerModal
const hasNextFile = computed(() => {
  if (!selectedFile.value) return false;
  const currentIndex = files.value.findIndex(f => f.path === selectedFile.value.path);
  const hasNextInList = files.value.slice(currentIndex + 1).some(f => !f.isDir);
  return hasNextInList || pagination.value.page < pagination.value.totalPages;
});

const hasPrevFile = computed(() => {
  if (!selectedFile.value) return false;
  const currentIndex = files.value.findIndex(f => f.path === selectedFile.value.path);
  const hasPrevInList = files.value.slice(0, currentIndex).some(f => !f.isDir);
  return hasPrevInList || pagination.value.page > 1;
});

const goToNextFile = async () => {
  if (!selectedFile.value) return;
  const currentIndex = files.value.findIndex(f => f.path === selectedFile.value.path);
  const nextInList = files.value.slice(currentIndex + 1).find(f => !f.isDir);

  if (nextInList) {
    router.push({ path: nextInList.path, query: { ...route.query, mode: 'preview' } });
  } else if (pagination.value.page < pagination.value.totalPages) {
    await fetchFiles(currentDir.value, pagination.value.page + 1);
    const firstInNew = files.value.find(f => !f.isDir);
    if (firstInNew) router.push({ path: firstInNew.path, query: { ...route.query, mode: 'preview' } });
  }
};

const goToPrevFile = async () => {
  if (!selectedFile.value) return;
  const currentIndex = files.value.findIndex(f => f.path === selectedFile.value.path);
  const prevInList = [...files.value.slice(0, currentIndex)].reverse().find(f => !f.isDir);

  if (prevInList) {
    router.push({ path: prevInList.path, query: { ...route.query, mode: 'preview' } });
  } else if (pagination.value.page > 1) {
    await fetchFiles(currentDir.value, pagination.value.page - 1);
    const lastInNew = [...files.value].reverse().find(f => !f.isDir);
    if (lastInNew) router.push({ path: lastInNew.path, query: { ...route.query, mode: 'preview' } });
  }
};

// Breadcrumb segments computed from currentDir
const breadcrumbs = computed(() => {
  const dirPath = currentDir.value || '';
  const parts = dirPath.split('/').filter(Boolean);
  return parts.map((part, index) => ({
    part: part,
    path: '/' + parts.slice(0, index + 1).join('/'),
  }));
});

const fetchFiles = async (dir, page = 1) => {
  loading.value = true;
  highlightedFile.value = null;

  // Use sorting from current route or default
  const sBy = route.query.sortBy || 'name';
  const sOrder = route.query.sortOrder || 'asc';

  try {
    const res = await axios.get(`${API_BASE}/files`, {
      params: {
        dir,
        page,
        sortBy: sBy,
        sortOrder: sOrder
      }
    });
    files.value = res.data.items || [];
    pagination.value = res.data.pagination || { ...DEFAULT_PAGINATION };
    currentDir.value = dir;
    fetchTags(files.value);

  } catch (error) {
    console.error('Failed to fetch files:', error);
  } finally {
    loading.value = false;
  }
};

const locateFile = async (path, mode, sortParams = {}) => {
  loading.value = true;
  const isPreview = mode === 'preview';
  const isDownload = mode === 'download';

  // Explicitly decode the path to handle Chinese characters correctly
  const decodedPath = decodeURIComponent(path);

  try {
    const res = await axios.get(`${API_BASE}/locate`, {
      params: {
        path: decodedPath,
        sortBy: sortParams.sortBy || 'name',
        sortOrder: sortParams.sortOrder || 'asc'
      }
    });
    files.value = res.data.items || [];
    pagination.value = res.data.pagination || { ...DEFAULT_PAGINATION };
    currentDir.value = res.data.dir;
    fetchTags(files.value);

    if (res.data.file) {
      highlightedFile.value = res.data.file;

      if (isPreview) {
        selectedFile.value = res.data.file;
      } else if (isDownload) {
        const downloadUrl = `${API_BASE}/file/content?path=${encodeURIComponent(res.data.file.path)}`;
        window.open(downloadUrl, '_blank');
        router.replace({ path: res.data.file.path, query: { ...route.query, mode: undefined } });
      } else {
        selectedFile.value = null;
      }
    } else {
      selectedFile.value = null;
    }
  } catch (error) {
    console.error('Failed to locate path:', error);
    router.push('/');
  } finally {
    loading.value = false;
  }
};

const handleDoubleClick = (file) => {
  if (file.isDir) {
    router.push({ path: file.path, query: route.query });
  } else {
    router.push({ path: file.path, query: { ...route.query, mode: 'preview' } });
  }
};

const toggleSort = (field) => {
  let newOrder = 'asc';
  if (route.query.sortBy === field) {
    newOrder = route.query.sortOrder === 'asc' ? 'desc' : 'asc';
  }

  // Push to URL, the watcher will trigger data load
  router.push({
    path: route.path,
    query: { ...route.query, sortBy: field, sortOrder: newOrder }
  });
};

const goUp = () => {
  if (currentDir.value === '/') return;
  const parts = currentDir.value.split('/').filter(Boolean);
  parts.pop();
  router.push({ path: '/' + parts.join('/'), query: route.query });
};

const handleFileUpload = (event) => {
  const target = event.target;
  if (!target.files || target.files.length === 0) return;

  const filesToUpload = Array.from(target.files);
  if (filesToUpload.length > 5) {
    alert('You can only upload up to 5 files at a time. The first 5 files will be processed.');
    filesToUpload.splice(5);
  }

  filesToUpload.forEach(file => {
    uploadQueue.value.push({
      id: Math.random().toString(36).substr(2, 9),
      file,
      name: file.name,
      progress: 0,
      status: 'pending', // pending, uploading, success, error
      errorMsg: ''
    });
  });

  if (fileInput.value) fileInput.value.value = '';
  processUploadQueue();
};

const triggerUpload = () => {
  fileInput.value?.click();
};

const copyPath = async () => {
  try {
    await navigator.clipboard.writeText(currentDir.value);
  } catch {
    const ta = document.createElement('textarea');
    ta.value = currentDir.value;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
  } finally {
    copied.value = true;
    setTimeout(() => { copied.value = false; }, 1500);
  }
};

const getIcon = (file) => {
  if (file.isDir) return Folder;
  const ext = file.name.split('.').pop()?.toLowerCase();
  if (['js', 'ts', 'py', 'html', 'css', 'json', 'yaml', 'yml', 'ini', 'config', 'cfg', 'toml', 'env', 'sh', 'bash', 'xml', 'sql', 'dockerfile', 'makefile', 'log', 'csv', 'rs', 'rb', 'php', 'java', 'c', 'cpp', 'h', 'hpp', 'swift', 'kt', 'r', 'lua', 'pl', 'ex', 'exs', 'zig', 'nim', 'conf', 'properties', 'go', 'vue'].includes(ext)) return Code;
  if (['jpg', 'png', 'gif', 'jpeg', 'webp', 'svg'].includes(ext)) return ImageIcon;
  if (['mp4', 'm4v', 'mov', 'webm', 'ogg', 'ogv', 'mkv', 'avi', 'wmv', 'flv', 'mpeg', 'mpg', '3gp', '3g2', 'ts', 'm2ts', 'mts'].includes(ext)) return Film;
  if (['mp3', 'wav', 'flac', 'aac', 'm4a'].includes(ext)) return FileMusic;
  if (['zip', 'rar', 'tar', 'gz', 'tgz', 'bz2', 'tbz', 'tbz2', 'xz', 'txz', '7z', 'zst', 'br', 'lz', 'lz4', 'lzma', 'cab', 'iso', 'dmg'].includes(ext)) return FolderArchive;
  if (ext === 'md') return SquareM;
  if (ext === 'txt') return FileType2;
  if (['pdf', 'docx', 'doc', 'xlsx', 'xls', 'pptx', 'ppt'].includes(ext)) return FileText;
  return File;
};

const getIconColor = (file) => {
  const icon = getIcon(file);
  if (icon === Folder) return 'text-blue-500';
  if (icon === Code) return 'text-yellow-500';
  if (icon === ImageIcon) return 'text-pink-500';
  if (icon === Film) return 'text-purple-500';
  if (icon === FileMusic) return 'text-emerald-500';
  if (icon === FolderArchive) return 'text-amber-600';
  if (icon === SquareM) return 'text-slate-600';
  if (icon === FileType2) return 'text-sky-500';

  if (icon === FileText) {
    const ext = file.name.split('.').pop()?.toLowerCase();
    if (ext === 'pdf') return 'text-red-500';
    if (['docx', 'doc'].includes(ext)) return 'text-blue-600';
    if (['xlsx', 'xls'].includes(ext)) return 'text-green-600';
    if (['pptx', 'ppt'].includes(ext)) return 'text-orange-500';
  }

  return 'text-gray-500';
};

const formatSize = (bytes) => {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
};

const closeViewer = () => {
  selectedFile.value = null;
  // Simply remove the mode parameter from the current URL.
  // This maintains the current path (even if we navigated via Next/Prev).
  router.push({ path: route.path, query: { ...route.query, mode: undefined } });
};

// Main Router Watcher
watch(
  () => ({ path: route.path, query: { ...route.query } }),
  (newRoute) => {
    const path = newRoute.path || '/';
    const mode = newRoute.query.mode;

    // Sync internal refs with URL for UI icons
    sortBy.value = newRoute.query.sortBy || 'name';
    sortOrder.value = newRoute.query.sortOrder || 'asc';

    // Locate the item and let the backend determine the correct page
    locateFile(decodeURIComponent(path), mode, {
      sortBy: sortBy.value,
      sortOrder: sortOrder.value
    });
  },
  { immediate: true }
);
</script>

<template>
  <div class="flex flex-col h-screen bg-gray-50">
    <!-- Header -->
    <header class="bg-white border-b border-gray-200 px-6 py-4 flex items-center shadow-sm relative z-20">
      <!-- Logo Container -->
      <div class="flex items-center shrink-0">
        <Cloud class="w-8 h-8 text-blue-600 mr-3" />
        <h1 class="text-xl font-bold text-gray-800 tracking-tight">File Browser</h1>
      </div>

      <!-- Search Bar Container -->
      <div class="flex-1 flex justify-center px-8">
        <div :class="['relative max-w-2xl transition-all duration-300', isSearchFocused ? 'w-full' : 'w-1/2']">
          <div class="relative flex items-center">
            <Search class="w-5 h-5 text-gray-400 absolute left-3" />
            <input
              type="text"
              v-model="searchQuery"
              @focus="isSearchFocused = true"
              @blur="isSearchFocused = false"
              @keydown.enter="debouncedSearch(true)"
              placeholder="Search files..."
              class="w-full pl-10 pr-10 py-2 bg-gray-50 border border-gray-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white transition-all shadow-sm"
            />
            <button
              v-if="searchQuery"
              @mousedown.prevent
              @click="searchQuery = ''"
              class="absolute right-3 p-1 rounded-full hover:bg-gray-100 text-gray-400 hover:text-gray-600 transition-colors focus:outline-none"
              title="Clear search"
            >
              <X class="w-4 h-4" />
            </button>
          </div>

          <!-- Search Results Dropdown -->
          <div v-if="isSearchFocused"
            class="absolute top-full mt-2 left-0 w-full bg-white border border-gray-200 rounded-lg shadow-xl overflow-hidden z-50 max-h-96 overflow-y-auto">
            <div v-if="searchQuery.length === 0" class="p-4 text-sm text-gray-600">
              <div class="mb-3">
                <p class="mb-2 font-medium">Type to search for files.</p>
                <p class="font-semibold text-gray-700 mt-3 mb-2">Special Modes:</p>
                <div class="flex flex-col gap-2 mb-4">
                  <div class="flex items-center gap-2">
                    <button @mousedown.prevent @click="insertToSearch('/semantic ')" class="px-2 py-1 bg-gray-100 hover:bg-gray-200 rounded text-xs font-mono text-gray-700 transition-colors shrink-0">/semantic</button>
                    <span class="text-xs text-gray-500">Search file contents based on semantic meaning</span>
                  </div>
                  <div class="flex items-center gap-2">
                    <button @mousedown.prevent @click="insertToSearch('/keywords ')" class="px-2 py-1 bg-gray-100 hover:bg-gray-200 rounded text-xs font-mono text-gray-700 transition-colors shrink-0">/keywords</button>
                    <span class="text-xs text-gray-500">Search file contents by keyword matches</span>
                  </div>
                </div>
                <p class="font-semibold text-gray-700 mb-2">Example Tag Filters:</p>
                <div class="flex flex-col gap-2">
                  <div v-for="item in [
                    { tag: '[ext:.txt]', desc: 'Filter by file extension' },
                    { tag: '[filename:foo.txt]', desc: 'Filter by specific filename' },
                    { tag: '[novel]', desc: 'Filter by custom tags you assigned' }
                  ]" :key="item.tag" class="flex items-center gap-2">
                    <button @mousedown.prevent
                            @click="insertToSearch(item.tag + ' ')"
                            class="px-2 py-0.5 text-xs rounded font-bold hover:opacity-80 transition-opacity shrink-0"
                            :class="formatTagDisplay(item.tag).colorClass">
                      {{ formatTagDisplay(item.tag).text }}
                    </button>
                    <span class="text-xs text-gray-500">{{ item.desc }}</span>
                  </div>
                </div>
              </div>
            </div>
            <div v-else-if="isSearchLoading" class="p-4 text-center text-gray-500 text-sm animate-pulse">
              Searching...
            </div>
            <template v-else>
              <ul v-if="paginatedSearchResults.length > 0">
                <li
                  v-for="(result, index) in paginatedSearchResults"
                  :key="result ? result.item_key : 'placeholder-' + index"
                  @mousedown.prevent
                  @click="result && handleResultClick(result)"
                  class="px-4 py-3 border-b border-gray-100 last:border-b-0 flex flex-col"
                  :class="result ? 'hover:bg-gray-50 cursor-pointer' : 'opacity-0 pointer-events-none select-none'"
                >
                  <template v-if="result">
                    <div class="flex flex-col mb-1 gap-1">
                      <div v-for="item in result.paths.slice(0, 2)" :key="item.path" class="flex items-center justify-between min-w-0">
                        <span class="block font-medium text-blue-600 truncate hover:underline">
                          {{ item.path }}
                        </span>
                        <div v-if="item.tags && item.tags.length > 0"
                             class="flex gap-1.5 ml-3 shrink-0 items-center">
                          <div v-for="tag in item.tags" :key="tag"
                               class="px-2 py-0.5 text-xs rounded font-bold"
                               :class="formatTagDisplay(tag).colorClass">
                            {{ formatTagDisplay(tag).text }}
                          </div>
                        </div>
                      </div>
                      <span v-if="result.paths.length > 2" class="block font-medium text-gray-400 truncate">
                        ...
                      </span>
                    </div>
                    <span v-if="result.snippet"
                          class="text-xs text-gray-600 mt-1 italic line-clamp-4"
                          v-html="result.snippet">
                    </span>
                  </template>
                  <template v-else>
                    <!-- Invisible placeholder to maintain height -->
                    <div class="flex items-center justify-between mb-1">
                      <div class="font-medium">&nbsp;</div>
                    </div>
                    <span class="text-xs mt-1">&nbsp;</span>
                  </template>
                </li>
              </ul>
              <div v-else class="p-4 text-center text-gray-500 text-sm">
                No results found.
              </div>

              <!-- Search Pagination Controls -->
              <div v-if="searchTotalPages > 1" class="border-t border-gray-100 bg-gray-50 flex items-center sticky bottom-0 w-full overflow-hidden">
                <button
                  @mousedown.prevent
                  @click="searchPage > 1 && searchPage--"
                  :disabled="searchPage <= 1"
                  class="w-1/3 py-3 flex justify-center items-center hover:bg-gray-200 disabled:opacity-30 disabled:hover:bg-transparent transition-colors border-r border-gray-100"
                >
                  <ChevronLeft class="w-5 h-5 text-gray-600" />
                </button>
                <div class="w-1/3 flex justify-center items-center select-none">
                  <span class="text-[10px] font-bold text-gray-500 uppercase tracking-widest">
                    {{ searchPage }} / {{ searchTotalPages }}
                  </span>
                </div>
                <button
                  @mousedown.prevent
                  @click="searchPage < searchTotalPages && searchPage++"
                  :disabled="searchPage >= searchTotalPages"
                  class="w-1/3 py-3 flex justify-center items-center hover:bg-gray-200 disabled:opacity-30 disabled:hover:bg-transparent transition-colors border-l border-gray-100"
                >
                  <ChevronRight class="w-5 h-5 text-gray-600" />
                </button>
              </div>
            </template>
          </div>

        </div>
      </div>
    </header>

    <!-- Main Workspace -->
    <main class="flex-1 overflow-hidden flex flex-col p-6">

      <!-- Breadcrumbs and Actions -->
      <div class="flex items-center justify-between mb-6">
        <div class="flex items-center text-sm text-gray-600 bg-white p-3 rounded-lg shadow-sm border border-gray-100 min-w-0 overflow-x-auto">
          <!-- Root button -->
          <button @click="router.push({ path: '/', query: route.query })" class="hover:bg-gray-100 px-2 py-1 rounded transition-colors flex items-center shrink-0"
                  :class="{ 'bg-blue-50 text-blue-700 font-semibold': currentDir === '/' }">
            Worktrees
          </button>

          <!-- Clickable breadcrumb for each path segment -->
          <template v-for="(crumb, index) in breadcrumbs" :key="crumb.path">
            <ChevronRight class="w-4 h-4 mx-1 text-gray-400 shrink-0" />
            <button
              @click="router.push({ path: crumb.path, query: route.query })"
              class="px-2 py-1 rounded transition-colors font-medium shrink-0 hover:bg-gray-100"
              :class="index === breadcrumbs.length - 1 && !selectedFile ? 'bg-blue-50 text-blue-700 font-semibold' : 'text-gray-600'"
            >
              {{ crumb.part }}
            </button>
          </template>

          <!-- Copy path button -->
          <button
            @click="copyPath"
            class="ml-2 p-1 rounded hover:bg-gray-100 transition-colors shrink-0"
            :title="copied ? 'Copied!' : 'Copy path to clipboard'"
          >
            <Check v-if="copied" class="w-4 h-4 text-green-500" />
            <ClipboardCopy v-else class="w-4 h-4 text-gray-400 hover:text-gray-600" />
          </button>
        </div>

        <div class="flex items-center gap-4 shrink-0">
          <button @click="handleRefresh" class="flex items-center px-4 py-2 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-lg transition-colors shadow-sm shrink-0">
            <RefreshCw class="w-5 h-5 mr-2" :class="{ 'animate-spin': loading }" />
            Refresh
          </button>

          <button @click="triggerUpload" class="flex items-center px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition-colors shadow-sm shrink-0">
            <UploadCloud class="w-5 h-5 mr-2" />
            Upload File(s)
          </button>
          <input type="file" ref="fileInput" class="hidden" @change="handleFileUpload" multiple />
        </div>
      </div>

      <!-- File List -->
      <div class="bg-white rounded-xl shadow-sm border border-gray-200 flex-1 flex flex-col overflow-hidden">
        <div class="flex-1 overflow-auto">
          <div v-if="loading" class="p-8 text-center text-gray-500 animate-pulse">Loading...</div>

          <table v-else class="w-full text-left border-collapse">
            <thead>
              <tr class="border-b border-gray-100 text-gray-500 text-sm">
                <th @click="toggleSort('name')" class="py-3 px-4 font-medium cursor-pointer hover:text-blue-600 transition-colors group select-none">
                  <div class="flex items-center">
                    Name
                    <span class="ml-1.5 inline-flex">
                      <ArrowUp v-if="sortBy === 'name' && sortOrder === 'asc'" class="w-3.5 h-3.5 text-blue-500" />
                      <ArrowDown v-else-if="sortBy === 'name' && sortOrder === 'desc'" class="w-3.5 h-3.5 text-blue-500" />
                      <div v-else class="w-3.5 h-3.5"></div>
                    </span>
                  </div>
                </th>
                <th @click="toggleSort('size')" class="py-3 px-4 font-medium w-32 cursor-pointer hover:text-blue-600 transition-colors group select-none">
                  <div class="flex items-center">
                    Size
                    <span class="ml-1.5 inline-flex">
                      <ArrowUp v-if="sortBy === 'size' && sortOrder === 'asc'" class="w-3.5 h-3.5 text-blue-500" />
                      <ArrowDown v-else-if="sortBy === 'size' && sortOrder === 'desc'" class="w-3.5 h-3.5 text-blue-500" />
                      <div v-else class="w-3.5 h-3.5"></div>
                    </span>
                  </div>
                </th>
                <th @click="toggleSort('mtime')" class="py-3 px-4 font-medium w-48 cursor-pointer hover:text-blue-600 transition-colors group select-none">
                  <div class="flex items-center">
                    Modified
                    <span class="ml-1.5 inline-flex">
                      <ArrowUp v-if="sortBy === 'mtime' && sortOrder === 'asc'" class="w-3.5 h-3.5 text-blue-500" />
                      <ArrowDown v-else-if="sortBy === 'mtime' && sortOrder === 'desc'" class="w-3.5 h-3.5 text-blue-500" />
                      <div v-else class="w-3.5 h-3.5"></div>
                    </span>
                  </div>
                </th>
                <th class="py-3 px-4 font-medium w-64 select-none">
                  Indexed
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="currentDir !== '/'"
                  @click="goUp()"
                  class="border-b border-gray-50 hover:bg-blue-50 cursor-pointer transition-colors select-none group">
                <td class="py-3 px-4 flex items-center">
                  <Folder class="w-6 h-6 mr-3 text-blue-400 group-hover:text-blue-500 transition-colors" />
                  <span class="text-gray-700 font-medium">..</span>
                </td>
                <td class="py-3 px-4 text-gray-400 text-sm">-</td>
                <td class="py-3 px-4 text-gray-400 text-sm">-</td>
                <td class="py-3 px-4 text-gray-400 text-sm">-</td>
              </tr>

              <tr v-for="file in files" :key="file.path"
                  @click="handleDoubleClick(file)"
                  class="border-b border-gray-50 hover:bg-blue-50 cursor-pointer transition-colors select-none group"
                  :class="{ 'bg-yellow-50': highlightedFile && highlightedFile.path === file.path }">
                <td class="py-3 px-4 flex items-center">
                  <component :is="getIcon(file)" class="w-6 h-6 mr-3 transition-colors" :class="[getIconColor(file), 'group-hover:opacity-80']" />
                  <span class="text-gray-700 font-medium group-hover:text-blue-700 transition-colors">{{ file.name }}</span>

                  <div v-if="tagsData[file.path]?.tags?.length" class="flex gap-1.5 ml-3 shrink-0 items-center">
                    <div v-for="tag in tagsData[file.path].tags" :key="tag"
                         class="px-2 py-0.5 text-xs rounded font-bold"
                         :class="formatTagDisplay(tag).colorClass">
                      {{ formatTagDisplay(tag).text }}
                    </div>
                  </div>
                </td>
                <td class="py-3 px-4 text-gray-500 text-sm">
                  {{ file.isDir ? '-' : formatSize(file.size) }}
                </td>
                <td class="py-3 px-4 text-gray-500 text-sm">
                  {{ new Date(file.mtime).toLocaleDateString() }}
                </td>
                <td class="py-3 px-4 text-gray-500 text-sm">
                  <span v-if="tagsData[file.path]?.indexed_time" class="truncate"
                    :title="formatIndexStatus(file.path)">
                    {{ formatIndexStatus(file.path) }}
                  </span>
                </td>
              </tr>

              <tr v-if="files.length === 0">
                <td colspan="4" class="py-12 text-center text-gray-400">This folder is empty.</td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- Pagination -->
        <div v-if="pagination.totalPages > 1" class="shrink-0 flex flex-col items-center gap-2 px-4 py-3 border-t border-gray-100 bg-white">
          <div class="flex items-center gap-2">
            <button
              @click="fetchFiles(currentDir, pagination.page - 1)"
              :disabled="pagination.page <= 1"
              class="flex items-center px-3 py-1.5 text-sm rounded-md border transition-colors disabled:opacity-30"
            >
              <ChevronLeft class="w-4 h-4 mr-1" /> Prev
            </button>
            <span class="text-sm text-gray-500 px-2">{{ pagination.page }} / {{ pagination.totalPages }}</span>
            <button
              @click="fetchFiles(currentDir, pagination.page + 1)"
              :disabled="pagination.page >= pagination.totalPages"
              class="flex items-center px-3 py-1.5 text-sm rounded-md border transition-colors disabled:opacity-30"
            >
              Next <ChevronRight class="w-4 h-4 ml-1" />
            </button>
          </div>
        </div>
      </div>
    </main>

    <!-- Viewer Modal -->
    <ViewerModal
      v-if="selectedFile"
      :file="selectedFile"
      :api-base="API_BASE"
      :current-dir="currentDir"
      :has-next="hasNextFile"
      :has-prev="hasPrevFile"
      @next="goToNextFile"
      @prev="goToPrevFile"
      @close="closeViewer"
    />

    <!-- Upload Progress Widget -->
    <div v-if="uploadQueue.length > 0" class="fixed bottom-6 right-6 w-80 bg-white rounded-xl shadow-2xl border border-gray-200 overflow-hidden flex flex-col z-50">
      <div class="px-4 py-3 bg-gray-50 border-b border-gray-200 flex justify-between items-center">
        <h3 class="text-sm font-semibold text-gray-700">Recent Uploads ({{ recentUploads.filter(i => i.status === 'success').length }}/{{ recentUploads.length }})</h3>
        <button @click="uploadQueue = uploadQueue.filter(i => i.status === 'uploading' || i.status === 'pending')" class="text-xs text-gray-500 hover:text-gray-700 transition-colors">Clear</button>
      </div>
      <div class="max-h-64 overflow-y-auto p-2 space-y-2 bg-white">
        <div v-for="item in recentUploads" :key="item.id" class="p-2 rounded-lg bg-gray-50 border border-gray-100 flex flex-col gap-1.5">
          <div class="flex justify-between items-center">
            <span class="text-xs font-medium text-gray-700 truncate mr-2" :title="item.name">{{ item.name }}</span>
            <div class="shrink-0 flex items-center">
              <span v-if="item.status === 'pending'" class="text-[10px] text-gray-500 font-medium">Pending</span>
              <span v-if="item.status === 'uploading'" class="text-[10px] text-blue-600 font-medium">{{ item.progress }}%</span>
              <CheckCircle v-if="item.status === 'success'" class="w-4 h-4 text-green-500" />
              <AlertCircle v-if="item.status === 'error' || item.status === 'cancelled'" class="w-4 h-4 text-red-500" />
              <button v-if="item.status === 'uploading' || item.status === 'pending'" @click="cancelUploadItem(item.id)" class="ml-1 text-gray-400 hover:text-red-500 transition-colors" title="Cancel upload">
                <X class="w-3.5 h-3.5" />
              </button>
              <button v-else @click="removeUploadItem(item.id)" class="ml-1 text-gray-400 hover:text-red-500 transition-colors" title="Remove">
                <X class="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
          <div class="w-full bg-gray-200 rounded-full h-1.5">
            <div class="bg-blue-600 h-1.5 rounded-full transition-all duration-300"
                 :class="{ 'bg-green-500': item.status === 'success', 'bg-red-500': item.status === 'error' || item.status === 'cancelled' }"
                 :style="{ width: item.status === 'pending' ? '0%' : (item.status === 'error' || item.status === 'cancelled' ? '100%' : item.progress + '%') }"></div>
          </div>
          <div v-if="(item.status === 'error' || item.status === 'cancelled') && item.errorMsg" class="text-[10px] text-red-500 mt-0.5 leading-tight">
            {{ item.errorMsg }}
          </div>
        </div>
      </div>
    </div>
    <!-- Indexing Progress Toast -->
    <div v-if="indexProgress" class="fixed bottom-6 left-6 w-80 bg-white border border-gray-200 shadow-xl rounded-lg z-50 overflow-hidden flex flex-col">
      <div class="bg-gray-50 px-4 py-2 border-b border-gray-200 flex justify-between items-center">
        <span class="text-sm font-semibold text-gray-700">Indexing in Progress</span>
        <button @click="indexProgress = null" class="text-gray-400 hover:text-gray-600 transition-colors focus:outline-none shrink-0" title="Hide">
          <X class="w-4 h-4" />
        </button>
      </div>
      <div class="p-4 flex flex-col gap-2">
        <div class="text-xs text-gray-500 mb-1">
          Files pending scan: {{ indexProgress.scan_buffer_size }}
        </div>
        <div class="flex flex-col gap-1.5">
          <div v-for="(item, idx) in indexProgress.index_buffer.slice(0, INDEX_PROGRESS_LIMIT)" :key="idx"
               class="flex items-center justify-between text-sm group">
            <span class="truncate text-gray-700 font-medium" :title="item.info.filepath">
              {{ item.info.filepath.split('/').pop() || item.info.filepath }}
            </span>
            <span class="text-xs text-gray-400 ml-2 whitespace-nowrap group-hover:text-gray-500">
              {{ formatSize(item.fts_doc_length + item.vec_doc_length) }}
            </span>
          </div>
          <div v-if="indexProgress.index_buffer.length > INDEX_PROGRESS_LIMIT"
               class="text-center text-gray-400 text-xs mt-1">
            <MoreVertical class="w-4 h-4 inline-block" />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
