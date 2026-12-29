import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { ElMessage, ElMessageBox, ElNotification } from 'element-plus'
// 模板组件由 Vite 按需引入，程序调用的服务需要单独加载样式。
import 'element-plus/es/components/message/style/css'
import 'element-plus/es/components/message-box/style/css'
import 'element-plus/es/components/notification/style/css'
import * as runtimeIcons from './runtimeIcons'
import axios from 'axios'
import { useUserStore } from '@/stores/user'
import i18n from './locales'

import App from './App.vue'
import router from './router'
import './assets/css/global.scss'

// 避免字体阻塞首屏，也兼容不允许内联事件处理器的 CSP。
const fonts = document.getElementById('brand-fonts')
if (fonts) {
  const enableFonts = () => { fonts.media = 'all' }
  if (fonts.sheet) enableFonts()
  else fonts.addEventListener('load', enableFonts, { once: true })
}

document.documentElement.lang = i18n.global.locale.value

// Axios 基础配置
axios.defaults.xsrfCookieName = 'csrftoken';
axios.defaults.xsrfHeaderName = 'X-CSRFToken';
axios.defaults.withCredentials = true; // 允许跨域带 Cookie

const app = createApp(App)

const pinia = createPinia()
app.use(pinia)

async function init() {
  try {
    const userStore = useUserStore()
    await userStore.initAuth()
  } catch (error) {
    // 获取用户信息失败，说明未登录，无需处理
  }

  // 字符串形式的图标无法由模板编译器静态解析。
  for (const [key, component] of Object.entries(runtimeIcons)) {
    app.component(key, component)
  }

  app.use(router)
  app.use(i18n)
  app.use(ElMessage)
  app.use(ElMessageBox)
  app.use(ElNotification)

  app.mount('#app')
}

init()

