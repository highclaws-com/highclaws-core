// Formatters shared across ui_console views.
import dayjs from 'dayjs'
import { useTranslation } from 'i18next-vue'

// Compact count: 2949232 -> '2.9M', 317000 -> '317K', 0 -> zero ('0' by default).
export const formatBigCount = (value, zero = '0') => {
  const count = Number(value || 0)
  if (count <= 0) return zero
  const units = ['', 'K', 'M', 'B', 'T']
  const i = Math.min(Math.floor(Math.log(count) / Math.log(1000)), units.length - 1)
  const compact = parseFloat((count / Math.pow(1000, i)).toFixed(1))
  return `${compact}${units[i]}`
}

export const formatBytes = (bytes) => {
  if (bytes <= 0) return '0 B'
  const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB']
  const i = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1)
  return `${parseFloat((bytes / 1024 ** i).toFixed(1))} ${units[i]}`
}

export const useTimeFormat = () => {
  const { i18next } = useTranslation()

  // Relative time, e.g. '5 minutes ago'.
  const formatTimeAgo = (date) => {
    if (!date) return ''
    // Accessing i18next.language triggers reactivity on language change
    const _lang = i18next.language
    return dayjs(date).fromNow()
  }

  // Full local date and time in the UI language.
  const formatDetailedTime = (date) => {
    if (!date) return ''
    return new Date(date).toLocaleString(i18next.language)
  }

  return { formatTimeAgo, formatDetailedTime }
}

