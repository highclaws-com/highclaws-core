<template>
  <div class="search-wrapper">
    <span class="search-box" @focus="isSearchFocused = true">
      <i class="pi pi-search" />
      <InputText
        v-model="searchQuery"
        :placeholder="t('search_placeholder')"
        @focus="isSearchFocused = true"
        @blur="isSearchFocused = false"
        @keydown.enter="runSearch(true)"
      />
      <button
        v-if="searchQuery"
        class="clear-btn"
        @mousedown.prevent
        @click="searchQuery = ''"
      >
        <i class="pi pi-times" />
      </button>
    </span>

    <div v-if="isSearchFocused" class="search-dropdown">
      <SearchHelp
        v-if="!searchQuery"
        :tag-hints="tagHints"
        :placeholder="t('search_placeholder') || 'Type to search for files.'"
        @insert="insertToSearch"
      />

      <div v-else-if="isSearchLoading" class="loading-state">
        Searching...
      </div>

      <template v-else>
        <ul v-if="paginatedSearchResults.length" class="flex flex-col">
          <li
            v-for="(result, index) in paginatedSearchResults"
            :key="result ? result.item_key : `placeholder-${index}`"
            class="dropdown-item px-4 py-3 flex flex-col"
            :class="result ? 'cursor-pointer' : 'opacity-0 pointer-events-none select-none'"
            @mousedown.prevent
            @click="result && openSearchResult(result)"
          >
            <SearchResultItem v-if="result" :result="result" />
            <template v-else>
              <div class="flex items-center justify-between mb-1">
                <div class="font-medium">&nbsp;</div>
              </div>
              <span class="text-xs mt-1">&nbsp;</span>
            </template>
          </li>
        </ul>

        <div v-else class="empty-state">
          {{ t('no_results') || 'No results found.' }}
        </div>

        <div v-if="searchTotalPages > 1" class="dropdown-pagination flex items-center sticky bottom-0 w-full overflow-hidden">
          <button
            class="w-1/3 py-3 flex justify-center items-center disabled:opacity-30 transition-colors dropdown-btn border-r"
            :disabled="searchPage <= 1"
            @mousedown.prevent
            @click="searchPage > 1 && searchPage--"
          >
            <i class="pi pi-chevron-left" />
          </button>
          <div class="w-1/3 flex justify-center items-center select-none">
            <span class="page-count">{{ searchPage }} / {{ searchTotalPages }}</span>
          </div>
          <button
            class="w-1/3 py-3 flex justify-center items-center disabled:opacity-30 transition-colors dropdown-btn border-l"
            :disabled="searchPage >= searchTotalPages"
            @mousedown.prevent
            @click="searchPage < searchTotalPages && searchPage++"
          >
            <i class="pi pi-chevron-right" />
          </button>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useTranslation } from 'i18next-vue'
import { useRoute, useRouter } from 'vue-router'
import axios from 'axios'
import InputText from 'primevue/inputtext'
import SearchHelp from './SearchHelp.vue'
import SearchResultItem from './SearchResultItem.vue'

const { t } = useTranslation()
const route = useRoute()
const router = useRouter()

const isSearchFocused = ref(false)
const searchQuery = ref('')
const searchResults = ref([])
const isSearchLoading = ref(false)
const searchPage = ref(1)

const SEARCH_API_BASE = import.meta.env.VITE_SEARCH_API_URL
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const searchPageSize = isLayoutDebug ? 3 : 5

const tagHints = [
  { tag: '[ext:.txt]', desc: 'Filter by file extension' },
  { tag: '[filename:foo.txt]', desc: 'Filter by specific filename' },
  { tag: '[novel]', desc: 'Filter by custom tags you assigned' },
]

const mockSearchResults = [
  {
    item_key: '1',
    paths: [
      { path: '/worktrees/tree1/project/archive/docs/document_v1.pdf', tags: [] },
      { path: '/worktrees/tree1/project/tmp/docs/document_v1.pdf', tags: ['[temp]'] },
    ],
    snippet: '...the updated quarterly projections for the upcoming fiscal year...',
  },
  {
    item_key: '2',
    paths: [{ path: '/worktrees/tree1/project/finance/Q3_Report.xlsx', tags: ['[finance]', '[confidential]'] }],
    snippet: '...financial overview for Q3 showing increased revenue margins...',
  },
  {
    item_key: '3',
    paths: [
      { path: '/worktrees/tree1/project/dev/src/utils.js', tags: ['[code]'] },
      { path: '/worktrees/tree1/project/backup/utils_v1.js', tags: ['[code]', '[backup]'] },
    ],
    snippet: '...export const formatData = (data) => { return data.trim(); }...',
  },
  {
    item_key: '4',
    paths: [{ path: '/worktrees/tree1/project/marketing/campaign_2024.pdf', tags: ['[marketing]'] }],
    snippet: '...the strategic marketing plan for the upcoming 2024 campaign highlighting key demographics...',
  },
  {
    item_key: '5',
    paths: [{ path: '/worktrees/tree1/project/dev/src/app.js', tags: ['[code]'] }],
    snippet: '...function initApp() { console.log("Starting application..."); }...',
  },
  {
    item_key: '6',
    paths: [{ path: '/worktrees/tree1/project/designs/project_assets', tags: ['[design]'] }],
    snippet: '',
  },
]

const visibleSearchResults = computed(() => (isLayoutDebug ? mockSearchResults : searchResults.value))

const paginatedSearchResults = computed(() => {
  if (!visibleSearchResults.value.length) return []
  const start = (searchPage.value - 1) * searchPageSize
  const results = visibleSearchResults.value.slice(start, start + searchPageSize)
  while (results.length < searchPageSize) results.push(null)
  return results
})

const searchTotalPages = computed(() => Math.ceil(visibleSearchResults.value.length / searchPageSize))

const parseSearchQuery = () => {
  const rawQuery = searchQuery.value.trim()
  const tagMatches = rawQuery.match(/\[.*?\]/g) || []
  let query = rawQuery.replace(/\[.*?\]/g, '').trim()
  let method = 'hybrid'

  const hasSemantic = query.includes('/semantic')
  const hasKeywords = query.includes('/keywords')
  if (hasSemantic && !hasKeywords) method = 'vec'
  if (hasKeywords && !hasSemantic) method = 'fts'

  query = query
    .replace(/\/semantic/g, '')
    .replace(/\/keywords/g, '')
    .replace(/\s+/g, ' ')
    .trim()

  return { method, query, rawQuery, tagMatches }
}

let searchTimer
const runSearch = (force = false) => {
  clearTimeout(searchTimer)

  const execute = async () => {
    const { method, query, rawQuery, tagMatches } = parseSearchQuery()

    if (isLayoutDebug) {
      searchResults.value = rawQuery ? mockSearchResults : []
      return
    }

    if ((!query && (tagMatches.length === 0 || method === 'vec')) || !SEARCH_API_BASE) {
      searchResults.value = []
      isSearchLoading.value = false
      return
    }

    try {
      isSearchLoading.value = true
      const payload = { query, limit: 30, snippet_length: 400, snippet_margin: 40 }
      if (tagMatches.length) payload.tags = tagMatches

      const [worktree] = (route.path || '/').split('/').filter(Boolean)
      if (worktree) payload.path_prefix = `/${worktree}`

      const { data } = await axios.post(`${SEARCH_API_BASE}/search/${method}`, payload)
      searchResults.value = (data.results || []).map((result, index) => ({
        item_key: result.hash || String(index),
        paths: result.paths || [],
        snippet: result.snippet || result.fts_snippet || result.vec_snippet || '',
      }))
    } catch {
      searchResults.value = []
    } finally {
      isSearchLoading.value = false
    }
  }

  if (force) execute()
  else searchTimer = setTimeout(execute, 300)
}

const openSearchResult = (result) => {
  const path = result.paths?.[0]?.path
  if (!path) return
  isSearchFocused.value = false
  router.push({ path, query: { ...route.query, mode: 'preview' } })
}

const insertToSearch = (text) => {
  searchQuery.value = text + (searchQuery.value ? ` ${searchQuery.value}` : '')
}

watch(searchQuery, () => {
  searchPage.value = 1
  runSearch()
})
</script>

<style scoped>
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
  background: var(--p-surface-100);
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
  border-color: var(--p-primary-color);
  box-shadow: 0 0 0 0.2rem color-mix(in srgb, var(--p-primary-color) 18%, transparent);
}

.search-box i {
  color: var(--p-surface-500);
}

.search-box :deep(.p-inputtext) {
  flex: 1;
  min-width: 0;
  border: none;
  background: transparent;
  color: var(--p-text-color);
  caret-color: var(--p-text-color);
  padding: 0.5rem 0;
  box-shadow: none !important;
}

.search-box :deep(.p-inputtext:enabled:focus) {
  border: none;
  outline: none;
  background: transparent;
  box-shadow: none !important;
}

.clear-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0.25rem;
  border: none;
  border-radius: 9999px;
  background: transparent;
  color: var(--p-surface-400);
  cursor: pointer;
  transition: background-color 0.15s, color 0.15s;
}

.clear-btn:hover {
  background: var(--p-surface-100);
  color: var(--p-surface-600);
}

.search-dropdown {
  position: absolute;
  top: 100%;
  left: 50%;
  z-index: 50;
  width: 32rem;
  max-width: 92vw;
  max-height: 24rem;
  margin-top: 0.5rem;
  overflow: hidden auto;
  transform: translateX(-50%);
  border: 1px solid var(--p-surface-200);
  border-radius: 0.5rem;
  background: var(--p-surface-0);
  color: var(--p-text-color);
  box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 8px 10px -6px rgba(0, 0, 0, 0.1);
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

.loading-state,
.empty-state,
.page-count {
  color: var(--p-text-muted-color);
}

.loading-state,
.empty-state {
  padding: 1rem;
  text-align: center;
  font-size: 0.875rem;
}

.loading-state {
  animation: pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite;
}

.page-count {
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.dropdown-pagination {
  border-top: 1px solid var(--p-surface-100);
  background: var(--p-surface-50);
}

.dropdown-btn {
  border-top: none;
  border-bottom: none;
  border-color: var(--p-surface-200);
  background: transparent;
  color: var(--p-text-muted-color);
}

.dropdown-btn:hover {
  background: var(--p-surface-100);
}

.p-dark .search-dropdown {
  border-color: var(--p-surface-700);
  background: var(--p-surface-900);
}

.p-dark .dropdown-item {
  border-color: var(--p-surface-800);
}

.p-dark .dropdown-item:hover {
  background: var(--p-surface-800);
}

.p-dark .dropdown-btn:hover {
  background: var(--p-surface-700);
}

.p-dark .dropdown-pagination {
  border-color: var(--p-surface-700);
  background: var(--p-surface-800);
}

.p-dark .dropdown-btn {
  border-color: var(--p-surface-700);
}

@media (max-width: 640px) {
  .search-wrapper,
  .search-wrapper:focus-within {
    width: 100%;
    min-width: 0;
  }

  .search-box {
    min-width: 0;
  }

  .search-dropdown {
    position: fixed;
    top: 3.75rem;
    left: 0.5rem;
    right: 0.5rem;
    width: auto;
    max-width: none;
    max-height: calc(100dvh - 4.25rem);
    transform: none;
  }
}
</style>
