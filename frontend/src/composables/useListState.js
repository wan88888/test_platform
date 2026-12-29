import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

function positiveInt(value, fallback) {
  const n = Number(value)
  return Number.isSafeInteger(n) && n > 0 ? n : fallback
}

// 只保存已应用的筛选项。默认值和空值不写入地址，false 表示已关闭的计划。
export function useListState(defaults, sizes, defaultSize = sizes[0]) {
  const route = useRoute()
  const router = useRouter()
  const path = route.path
  const query = route.query
  const currentPage = ref(positiveInt(query.page, 1))
  const pageSize = ref(sizes.includes(Number(query.page_size)) ? Number(query.page_size) : defaultSize)
  const filters = reactive({ ...defaults })
  for (const key of Object.keys(defaults)) {
    const value = query[key]
    if (typeof value !== 'string' || !value) continue
    if (['project', 'version', 'assignee'].includes(key)) {
      filters[key] = positiveInt(value, defaults[key])
    } else if (key === 'is_active') {
      if (['true', 'false'].includes(value)) filters[key] = value === 'true'
    } else {
      filters[key] = value
    }
  }

  function syncQuery() {
    if (route.path !== path) return
    const next = {}
    if (currentPage.value > 1) next.page = String(currentPage.value)
    if (pageSize.value !== defaultSize) next.page_size = String(pageSize.value)
    for (const [key, value] of Object.entries(filters)) {
      if (value != null && value !== '') next[key] = String(value)
    }
    if (router.resolve({ path, query: next }).fullPath !== route.fullPath) {
      router.replace({ path, query: next })
    }
  }

  // DRF rejects out-of-range pages after a deletion or a stale bookmark.
  function retryFirstPage(error) {
    if (error.response?.status !== 404 || currentPage.value <= 1) return false
    currentPage.value = 1
    return true
  }

  return { currentPage, pageSize, filters, syncQuery, retryFirstPage }
}
