import { computed } from 'vue'
import { i18n } from '../i18n/index.js'

const locale = i18n.global.locale
const dateFormat = computed(() => new Intl.DateTimeFormat(locale.value, { dateStyle: 'medium', timeStyle: 'medium' }))
const numberFormat = computed(() => new Intl.NumberFormat(locale.value, { maximumFractionDigits: 3 }))
export function translatedLabel(group, value, fallback = value) {
  const key = `${group}.${value}`
  return i18n.global.te(key) ? i18n.global.t(key) : fallback
}

export const kindLabel = (kind) => translatedLabel('kinds', kind)
export const date = (value) => value
  ? dateFormat.value.format(new Date(value)) : '—'
export const number = (value, unit = '') => value == null ? '—'
  : `${numberFormat.value.format(value)}${unit}`
export const projectUrl = (id) => `#/projects/${encodeURIComponent(id)}`
export const aeProjectUrl = (id) => `#/ae/projects/${encodeURIComponent(id)}`
export const layoutUrl = (host, projectId, itemId) => `#/layout/${host}/${encodeURIComponent(projectId)}/${encodeURIComponent(itemId)}`
