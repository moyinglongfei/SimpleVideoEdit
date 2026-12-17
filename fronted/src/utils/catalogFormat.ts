import { computed } from 'vue'
import { i18n } from '../i18n/index'

const locale = i18n.global.locale
const dateFormat = computed(() => new Intl.DateTimeFormat(locale.value, { dateStyle: 'medium', timeStyle: 'medium' }))
const numberFormat = computed(() => new Intl.NumberFormat(locale.value, { maximumFractionDigits: 3 }))
export function translatedLabel(group: string, value: string | number, fallback = value) {
  const key = `${group}.${value}`
  return i18n.global.te(key) ? i18n.global.t(key) : fallback
}

export const kindLabel = (kind: string) => translatedLabel('kinds', kind)
export const date = (value: string | null | undefined) => value
  ? dateFormat.value.format(new Date(value)) : '—'
export const number = (value: number | null | undefined, unit = '') => value == null ? '—'
  : `${numberFormat.value.format(value)}${unit}`
export const projectUrl = (id: string) => `#/projects/${encodeURIComponent(id)}`
export const aeProjectUrl = (id: string) => `#/ae/projects/${encodeURIComponent(id)}`
export const layoutUrl = (host: 'pr' | 'ae', projectId: string, itemId: string) => `#/layout/${host}/${encodeURIComponent(projectId)}/${encodeURIComponent(itemId)}`
