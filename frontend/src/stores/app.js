import { defineStore } from 'pinia'
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import i18n, { prepareLanguage } from '@/locales'

export const useAppStore = defineStore('app', () => {
  // 状态：当前语言
  const language = ref(i18n.global.locale.value)

  // 动作：切换语言
  let revision = 0
  const setLanguage = async (lang) => {
    const current = ++revision
    try {
      await prepareLanguage(lang)
    } catch {
      if (current === revision) ElMessage.error(language.value === 'en' ? 'Unable to load language' : '语言包加载失败')
      return
    }
    if (current !== revision) return
    language.value = lang
    // 1. 修改 i18n 实例语言
    i18n.global.locale.value = lang
    // 2. 持久化
    localStorage.setItem('app-lang', lang)
    // 3. 设置 HTML 标签 lang 属性，利于 SEO 和浏览器识别
    document.querySelector('html')?.setAttribute('lang', lang)
  }

  return { language, setLanguage }
})
