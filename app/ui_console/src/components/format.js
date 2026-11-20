// Formatters shared across ui_console views.
import dayjs from 'dayjs'
import i18next from 'i18next'

// Compact count: 2949232 -> '2.9M', 317000 -> '317K', 0 -> zero ('0' by default).
export const formatBigCount = (value, zero = '0') => {
  const count = Number(value || 0)
  if (count <= 0) return zero
  const units = ['', 'K', 'M', 'B', 'T']
  const i = Math.min(Math.floor(Math.log(count) / Math.log(1000)), units.length - 1)
  const compact = parseFloat((count / Math.pow(1000, i)).toFixed(1))
  return `${compact}${units[i]}`
}

// Relative time, e.g. '5 minutes ago'.
export const formatTimeAgo = (date) => {
  if (!date) return ''
  // Accessing i18next.language triggers reactivity on language change
  const _lang = i18next.language
  return dayjs(date).fromNow()
}

// Full local date and time in the UI language.
export const formatDetailedTime = (date) => {
  if (!date) return ''
  return new Date(date).toLocaleString(i18next.language)
}

