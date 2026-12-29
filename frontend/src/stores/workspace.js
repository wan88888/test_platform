import { computed, ref, shallowRef, watch } from 'vue'
import { defineStore } from 'pinia'
import { useUserStore } from './user'
import { useAccess } from './access'
import { labels } from '@/layout/navigation'

const defaults = [
  '/ai-generation/testcases/create',
  '/defects/create',
  '/ai-generation/requirement-analysis',
  '/api-testing/interfaces',
  '/ai-generation/executions'
]
const safePage = (path) => typeof path === 'string' && Object.hasOwn(labels, path)

// Only remember route identifiers, never form content, search text or callback parameters.
const safeVisit = (path) =>
  safePage(path) ||
  (typeof path === 'string' &&
    /^\/(?:ai-generation\/(?:projects|testcases|reviews|executions)|defects|performance-testing\/(?:scenarios|executions))\/\d+$/.test(
      path
    ))

export const useWorkspace = defineStore('workspace', () => {
  const user = useUserStore()
  const access = useAccess()
  const prefs = ref({})
  const picker = shallowRef(null)
  const searchOpen = ref(false)
  const tabs = ref([])
  const key = computed(() => user.user?.id && 'testhub:workspace:' + user.user.id)

  watch(
    key,
    (value) => {
      let raw
      try {
        raw = value && JSON.parse(localStorage.getItem(value))
      } catch {
        /* private browsing */
      }
      prefs.value = {
        projects: { ...raw?.projects },
        favorites: Array.isArray(raw?.favorites) ? raw.favorites.filter(safePage) : [...defaults],
        recent: Array.isArray(raw?.recent) ? raw.recent.filter(safeVisit) : [],
        landing: safePage(raw?.landing) ? raw.landing : '/home',
        tabs: !!raw?.tabs,
        collapsed: !!raw?.collapsed
      }
      searchOpen.value = false
      tabs.value = []
    },
    { immediate: true, flush: 'sync' }
  )
  watch(
    prefs,
    (state) => {
      try {
        if (key.value) localStorage.setItem(key.value, JSON.stringify(state))
      } catch {
        /* memory only */
      }
    },
    { deep: true }
  )

  function project(module, requested = prefs.value.projects[module]) {
    return access.projects.find((p) => p.module === module && p.id === Number(requested))?.id || null
  }

  function remember(module, id) {
    prefs.value.projects[module] = project(module, id)
  }

  function visit(path) {
    if (!safeVisit(path) || path === '/home') return
    prefs.value.recent = [path, ...prefs.value.recent.filter((item) => item !== path)].slice(0, 8)
  }

  function star(path) {
    if (!safePage(path)) return
    const list = prefs.value.favorites
    if (list.includes(path)) list.splice(list.indexOf(path), 1)
    else list.push(path)
  }

  const options = computed(() => {
    if (!picker.value) return []
    const ids = new Set(access.projects.filter((p) => p.module === picker.value.module).map((p) => p.id))
    return picker.value.options().filter((p) => ids.has(p.id))
  })
  return { prefs, tabs, picker, searchOpen, options, project, remember, visit, star }
})
