import { reactive } from 'vue'

export const globalState = reactive({
  searchQuery: '',
  searchOpen: false,
  searchResults: [],
  isSearchLoading: false
})
