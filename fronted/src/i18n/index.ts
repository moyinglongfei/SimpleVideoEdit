import { createI18n } from 'vue-i18n'
import en from './en.json'
import zhCN from './zh-CN.json'

const preferenceKey = 'simple-video-edit.language'
const storedLocale = localStorage.getItem(preferenceKey)

export const i18n = createI18n({
  legacy: false,
  locale: storedLocale === 'en' ? 'en' : 'zh-CN',
  fallbackLocale: 'zh-CN',
  messages: { en, 'zh-CN': zhCN },
})

export function setLanguage(locale: 'en' | 'zh-CN') {
  i18n.global.locale.value = locale
  document.documentElement.lang = locale
  localStorage.setItem(preferenceKey, locale)
}

document.documentElement.lang = i18n.global.locale.value
