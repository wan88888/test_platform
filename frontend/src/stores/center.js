import { computed, ref, watch } from 'vue'
import { defineStore } from 'pinia'
import { ElNotification } from 'element-plus'
import i18n from '@/locales'
import api from '@/utils/api'
import { useUserStore } from './user'

export const kinds = ['api', 'ui', 'suite', 'browser', 'app', 'perf', 'ai', 'analysis']
export const active = (row) => ['pending', 'running'].includes(row?.status)
export const taskDetail = (kind, id) => api.get(`/governance/center/${kind}/${id}/`)

export const useCenter = defineStore('center', () => {
  const user = useUserStore()
  const { t } = i18n.global
  const options = ref(null)
  const notices = ref([])
  const unread = computed(() => notices.value.filter((item) => !item.read))
  const running = ref(0)
  const tick = ref(0)
  const unavailable = ref(false)
  const check = ref(null)
  let timer,
    resolveCheck,
    generation = 0

  function finish(confirmed = false) {
    check.value = null
    resolveCheck?.(confirmed)
    resolveCheck = null
  }

  function confirm(kind, id, params = {}) {
    finish()
    check.value = { kind, id, params }
    return new Promise((resolve) => {
      resolveCheck = resolve
    })
  }

  // Queue mutations so visibility refreshes cannot replace a pending read or preference update.
  let writes = Promise.resolve()
  let pending = 0
  function refresh(method = 'get', data) {
    if (method === 'get') return pending ? writes : request(method)
    const owner = user.user?.id
    pending++
    writes = writes
      .then(() => {
        if (owner && owner === user.user?.id) return request(method, data)
      })
      .finally(() => {
        pending--
      })
    return writes
  }

  async function request(method, data) {
    if (!user.isAuthenticated || (document.hidden && method === 'get')) return
    clearTimeout(timer)
    const current = ++generation
    try {
      const { data: result } = await api({ method, url: '/governance/inbox/', data })
      if (current !== generation) return
      if (method === 'get' && options.value && result.options.toast) {
        const known = new Set(notices.value.map((item) => item.key))
        const fresh = result.results.filter((item) => !item.read && !known.has(item.key))
        if (fresh.length) {
          ElNotification({
            title: t('center.notifications'),
            message:
              fresh.length > 1
                ? t('center.new', { count: fresh.length })
                : fresh[0].title + ' · ' + t('center.' + fresh[0].status),
            type: fresh.some((item) => item.status === 'failed') ? 'warning' : 'info'
          })
        }
      }
      notices.value = result.results
      options.value = result.options
      running.value = result.running
      unavailable.value = false
      return true
    } catch {
      if (current === generation) unavailable.value = true
      return false
    } finally {
      if (current === generation) {
        tick.value++
        timer = setTimeout(() => refresh(), (options.value?.interval || 15) * 1000)
      }
    }
  }

  function visibility() {
    clearTimeout(timer)
    if (!document.hidden) refresh()
  }

  watch(
    () => user.isAuthenticated && user.user.id,
    (id) => {
      generation++
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', visibility)
      finish()
      options.value = null
      notices.value = []
      running.value = 0
      unavailable.value = false
      if (id) {
        document.addEventListener('visibilitychange', visibility)
        request('get')
      }
    },
    { immediate: true }
  )

  return { options, notices, unread, running, tick, unavailable, refresh, check, finish, confirm }
})
