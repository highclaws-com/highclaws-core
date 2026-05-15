<template>
  <div class="app-container">
    <Toast />
    <ConfirmDialog />

    <Toolbar class="header-glass">
      <template #start>
        <div class="title-block">
          <i class="pi pi-folder" />
          <span class="toolbar-title">{{ t('app_title') }}</span>
        </div>
      </template>
      <template #center>
        <div class="search-wrapper">
          <span class="search-box" @focus="isSearchFocused = true">
            <i class="pi pi-search" />
            <InputText
              v-model="globalState.searchQuery"
              :placeholder="t('search_placeholder')"
              @focus="isSearchFocused = true"
              @blur="isSearchFocused = false"
              @keydown.enter="runSearch(true)"
            />
            <button
              v-if="globalState.searchQuery"
              @mousedown.prevent
              @click="globalState.searchQuery = ''"
              class="clear-btn"
            >
              <i class="pi pi-times" />
            </button>
          </span>

          <!-- Search Results Dropdown -->
          <div v-if="isSearchFocused"
            class="search-dropdown">
            <div v-if="globalState.searchQuery.length === 0" class="p-4 text-sm" style="color: var(--p-text-muted-color)">
              <div class="mb-3">
                <p class="mb-2 font-medium" style="color: var(--p-text-color)">{{ t('search_placeholder') || 'Type to search for files.' }}</p>
                <p class="font-semibold mt-3 mb-2" style="color: var(--p-text-color)">Special Modes:</p>
                <div class="flex flex-col gap-2 mb-4">
                  <div class="flex items-center gap-2">
                    <button @mousedown.prevent @click="insertToSearch('/semantic ')" class="cmd-btn px-2 py-1 rounded text-xs font-mono shrink-0 transition-colors">/semantic</button>
                    <span class="text-xs">Search file contents based on semantic meaning</span>
                  </div>
                  <div class="flex items-center gap-2">
                    <button @mousedown.prevent @click="insertToSearch('/keywords ')" class="cmd-btn px-2 py-1 rounded text-xs font-mono shrink-0 transition-colors">/keywords</button>
                    <span class="text-xs">Search file contents by keyword matches</span>
                  </div>
                </div>
                <p class="font-semibold mb-2" style="color: var(--p-text-color)">Example Tag Filters:</p>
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
                    <span class="text-xs">{{ item.desc }}</span>
                  </div>
                </div>
              </div>
            </div>
            <div v-else-if="globalState.isSearchLoading" class="p-4 text-center text-sm animate-pulse" style="color: var(--p-text-muted-color)">
              Searching...
            </div>
            <template v-else>
              <ul v-if="paginatedSearchResults.length > 0" class="flex flex-col">
                <li
                  v-for="(result, index) in paginatedSearchResults"
                  :key="result ? result.item_key : 'placeholder-' + index"
                  @mousedown.prevent
                  @click="result && openSearchResult(result)"
                  class="dropdown-item px-4 py-3 flex flex-col"
                  :class="result ? 'cursor-pointer' : 'opacity-0 pointer-events-none select-none'"
                >
                  <template v-if="result">
                    <div class="flex flex-col mb-1 gap-1">
                      <div v-for="item in result.paths.slice(0, 2)" :key="item.path" class="flex items-center justify-between min-w-0">
                        <span class="block font-medium truncate hover:underline" style="color: var(--p-primary-color)">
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
                      <span v-if="result.paths.length > 2" class="block font-medium truncate" style="color: var(--p-text-muted-color)">
                        ...
                      </span>
                    </div>
                    <span v-if="result.snippet"
                          class="text-xs mt-1 italic line-clamp-4"
                          style="color: var(--p-text-muted-color)"
                          v-html="result.snippet">
                    </span>
                  </template>
                  <template v-else>
                    <div class="flex items-center justify-between mb-1">
                      <div class="font-medium">&nbsp;</div>
                    </div>
                    <span class="text-xs mt-1">&nbsp;</span>
                  </template>
                </li>
              </ul>
              <div v-else class="p-4 text-center text-sm" style="color: var(--p-text-muted-color)">
                {{ t('no_results') || 'No results found.' }}
              </div>

              <!-- Search Pagination Controls -->
              <div v-if="searchTotalPages > 1" class="dropdown-pagination flex items-center sticky bottom-0 w-full overflow-hidden">
                <button
                  @mousedown.prevent
                  @click="searchPage > 1 && searchPage--"
                  :disabled="searchPage <= 1"
                  class="w-1/3 py-3 flex justify-center items-center disabled:opacity-30 transition-colors dropdown-btn border-r"
                >
                  <i class="pi pi-chevron-left" />
                </button>
                <div class="w-1/3 flex justify-center items-center select-none">
                  <span class="text-[10px] font-bold uppercase tracking-widest" style="color: var(--p-text-muted-color)">
                    {{ searchPage }} / {{ searchTotalPages }}
                  </span>
                </div>
                <button
                  @mousedown.prevent
                  @click="searchPage < searchTotalPages && searchPage++"
                  :disabled="searchPage >= searchTotalPages"
                  class="w-1/3 py-3 flex justify-center items-center disabled:opacity-30 transition-colors dropdown-btn border-l"
                >
                  <i class="pi pi-chevron-right" />
                </button>
              </div>
            </template>
          </div>
        </div>
      </template>
      <template #end>
        <div class="actions-group">
          <Button
            :icon="isDark ? 'pi pi-sun' : 'pi pi-moon'"
            text
            rounded
            :aria-label="isDark ? t('light_mode') : t('dark_mode')"
            @click="toggleTheme"
          />
          <Button icon="pi pi-language" text rounded :aria-label="t('language')" @click="onLangClick" />
          <Menu ref="langMenu" :model="langItems" :popup="true" />
        </div>
      </template>
    </Toolbar>

    <main class="main-container">
      <router-view />
    </main>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { usePrimeVue } from 'primevue/config'
import { useTranslation } from 'i18next-vue'
import { useRoute, useRouter } from 'vue-router'
import axios from 'axios'
import Button from 'primevue/button'
import ConfirmDialog from 'primevue/confirmdialog'
import Menu from 'primevue/menu'
import Toast from 'primevue/toast'
import Toolbar from 'primevue/toolbar'
import InputText from 'primevue/inputtext'
import { globalState } from './state'

const { i18next, t } = useTranslation()
const primevue = usePrimeVue()
const route = useRoute()
const router = useRouter()
const isDark = ref(false)
const langMenu = ref()

const isSearchFocused = ref(false)
const searchPage = ref(1)
const SEARCH_API_BASE = import.meta.env.VITE_SEARCH_API_URL
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'

const searchPageSize = isLayoutDebug ? 3 : 5

const mockSearchResults = [
  {
    item_key: '1',
    paths: [
      { path: '/worktrees/tree1/project/archive/docs/document_v1.pdf', tags: [] },
      { path: '/worktrees/tree1/project/tmp/docs/document_v1.pdf', tags: ['[temp]'] }
    ],
    snippet: '...the updated quarterly projections for the upcoming fiscal year...'
  },
  {
    item_key: '2',
    paths: [{ path: '/worktrees/tree1/project/finance/Q3_Report.xlsx', tags: ['[finance]', '[confidential]'] }],
    snippet: '...financial overview for Q3 showing increased revenue margins...'
  },
  {
    item_key: '3',
    paths: [
      { path: '/worktrees/tree1/project/dev/src/utils.js', tags: ['[code]'] },
      { path: '/worktrees/tree1/project/backup/utils_v1.js', tags: ['[code]', '[backup]'] }
    ],
    snippet: '...export const formatData = (data) => { return data.trim(); }...'
  },
  {
    item_key: '4',
    paths: [{ path: '/worktrees/tree1/project/marketing/campaign_2024.pdf', tags: ['[marketing]'] }],
    snippet: '...the strategic marketing plan for the upcoming 2024 campaign highlighting key demographics...'
  },
  {
    item_key: '5',
    paths: [{ path: '/worktrees/tree1/project/dev/src/app.js', tags: ['[code]'] }],
    snippet: '...function initApp() { console.log("Starting application..."); }...'
  },
  {
    item_key: '6',
    paths: [{ path: '/worktrees/tree1/project/designs/project_assets', tags: ['[design]'] }],
    snippet: ''
  }
]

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

const paginatedSearchResults = computed(() => {
  const sourceList = isLayoutDebug ? mockSearchResults : globalState.searchResults
  if (!sourceList.length) return []
  const start = (searchPage.value - 1) * searchPageSize
  const end = start + searchPageSize
  const results = sourceList.slice(start, end)
  while (results.length < searchPageSize) results.push(null)
  return results
})

const searchTotalPages = computed(() => {
  const sourceList = isLayoutDebug ? mockSearchResults : globalState.searchResults
  return Math.ceil(sourceList.length / searchPageSize)
})

let searchTimer
const runSearch = (force = false) => {
  clearTimeout(searchTimer)
  const execute = async () => {
    const rawQuery = globalState.searchQuery.trim()
    const tagMatches = rawQuery.match(/\[.*?\]/g) || []
    const cleanQuery = rawQuery.replace(/\[.*?\]/g, '').trim()
    let method = 'hybrid'
    let query = cleanQuery

    if (isLayoutDebug) {
      globalState.searchResults = rawQuery ? mockSearchResults : []
      return
    }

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
      globalState.searchResults = []
      globalState.isSearchLoading = false
      return
    }
    try {
      globalState.isSearchLoading = true
      const payload = { query, limit: 30, snippet_length: 400, snippet_margin: 40 }
      if (tagMatches.length) payload.tags = tagMatches
      const path = route.path || '/'
      const parts = path.split('/').filter(Boolean)
      if (parts.length) payload.path_prefix = `/${parts[0]}`
      const { data } = await axios.post(`${SEARCH_API_BASE}/search/${method}`, payload)
      globalState.searchResults = (data.results || []).map((result, index) => ({
        item_key: result.hash || String(index),
        paths: result.paths || [],
        snippet: result.snippet || result.fts_snippet || result.vec_snippet || '',
      }))
    } catch {
      globalState.searchResults = []
    } finally {
      globalState.isSearchLoading = false
    }
  }
  if (force) { execute() } else { searchTimer = setTimeout(execute, 300) }
}

const openSearchResult = (result) => {
  const path = result.paths?.[0]?.path
  if (!path) return
  isSearchFocused.value = false
  router.push({ path, query: { ...route.query, mode: 'preview' } })
}

const insertToSearch = (text) => {
  globalState.searchQuery = text + (globalState.searchQuery ? ' ' + globalState.searchQuery : '')
}

watch(() => globalState.searchQuery, () => {
  searchPage.value = 1
  runSearch()
})

const langItems = [
  { label: 'English', command: () => i18next.changeLanguage('en') },
  { label: '中文', command: () => i18next.changeLanguage('zh') },
  { label: 'Français', command: () => i18next.changeLanguage('fr') },
  { label: '日本語', command: () => i18next.changeLanguage('ja') },
]

watch(() => i18next.language, () => {
  if (i18next.exists('primevue', { returnObjects: true })) {
    const pvLocale = t('primevue', { returnObjects: true })
    if (pvLocale && typeof pvLocale === 'object') {
      primevue.config.locale = { ...primevue.config.locale, ...pvLocale, aria: { ...primevue.config.locale?.aria, ...pvLocale.aria } }
    }
  }
}, { immediate: true })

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

.p-dark .header-glass {
  background: color-mix(in srgb, var(--p-surface-900) 60%, transparent);
  border-color: color-mix(in srgb, var(--p-surface-700) 30%, transparent);
}


.title-block {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.title-block i {
  font-size: 1.5rem;
  color: var(--p-primary-500);
}

.search-wrapper {
  position: relative;
  display: flex;
  justify-content: center;
  transition: all 0.3s;
}

.search-wrapper:focus-within {
  min-width: 280px;
  max-width: 600px;
  width: 100%;
}

.search-box {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-width: 280px;
  max-width: 400px;
  width: 100%;
  padding: 0 0.75rem;
  border: 1px solid var(--p-surface-border);
  border-radius: 999px;
  background: var(--p-surface-0);
  transition: border-color 0.2s, box-shadow 0.2s, min-width 0.3s, max-width 0.3s;
}

.search-wrapper:focus-within .search-box {
  max-width: 600px;
}

.p-dark .search-box {
  border-color: var(--p-surface-700);
  background: var(--p-surface-900);
}

.search-box:focus-within {
  border-color: var(--p-primary-400);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--p-primary-400) 20%, transparent);
}

.search-box i {
  color: var(--p-surface-500);
}

.search-box :deep(.p-inputtext) {
  flex: 1;
  min-width: 0;
  border: none;
  background: transparent;
  padding: 0.5rem 0;
  box-shadow: none !important;
}

.clear-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0.25rem;
  border-radius: 9999px;
  color: var(--p-surface-400);
  transition: background-color 0.15s, color 0.15s;
  border: none;
  background: transparent;
  cursor: pointer;
}

.clear-btn:hover {
  background: var(--p-surface-100);
  color: var(--p-surface-600);
}

.search-dropdown {
  position: absolute;
  top: 100%;
  margin-top: 0.5rem;
  left: 50%;
  transform: translateX(-50%);
  width: 32rem;
  max-width: 92vw;
  background: var(--p-surface-0);
  color: var(--p-text-color);
  border: 1px solid var(--p-surface-200);
  border-radius: 0.5rem;
  box-shadow: 0 20px 25px -5px rgba(0,0,0,0.1), 0 8px 10px -6px rgba(0,0,0,0.1);
  overflow: hidden;
  z-index: 50;
  max-height: 24rem;
  overflow-y: auto;
}

.dropdown-item {
  border-bottom: 1px solid var(--p-surface-100);
  transition: background-color 0.2s;
}
.dropdown-item:last-child {
  border-bottom: none;
}
.dropdown-item:hover {
  background: var(--p-surface-50);
}

.cmd-btn {
  background: var(--p-surface-100);
  color: var(--p-text-color);
  border: none;
}
.cmd-btn:hover {
  background: var(--p-surface-200);
}

.dropdown-pagination {
  border-top: 1px solid var(--p-surface-100);
  background: var(--p-surface-50);
}
.dropdown-btn {
  color: var(--p-text-muted-color);
  border-color: var(--p-surface-200);
  background: transparent;
  border-top: none;
  border-bottom: none;
}
.dropdown-btn:hover {
  background: var(--p-surface-100);
}

.p-dark .search-dropdown {
  background: var(--p-surface-900);
  border-color: var(--p-surface-700);
}
.p-dark .dropdown-item {
  border-color: var(--p-surface-800);
}
.p-dark .dropdown-item:hover {
  background: var(--p-surface-800);
}
.p-dark .cmd-btn {
  background: var(--p-surface-800);
}
.p-dark .cmd-btn:hover {
  background: var(--p-surface-700);
}
.p-dark .dropdown-pagination {
  background: var(--p-surface-800);
  border-color: var(--p-surface-700);
}
.p-dark .dropdown-btn {
  border-color: var(--p-surface-700);
}
.p-dark .dropdown-btn:hover {
  background: var(--p-surface-700);
}

.actions-group {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.main-container {
  width: 100%;
  max-width: 1220px;
  margin: 0 auto;
  padding: 1.25rem;
}

@media (max-width: 640px) {
  .main-container {
    padding: 0.75rem;
  }

  .search-box {
    min-width: 200px;
  }

  .search-dropdown {
    width: 95vw;
  }
}
</style>
