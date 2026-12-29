<template>
  <el-dialog
    v-model="ws.searchOpen"
    class="workspace-search"
    width="min(650px, 94vw)"
    top="10vh"
    :title="t('work.search')"
    append-to-body
    @open="open"
    @opened="input?.focus()"
    @closed="term = ''"
  >
    <div @keydown.down.prevent="move(1)" @keydown.up.prevent="move(-1)" @keydown.enter="enter">
      <el-input
        ref="input"
        v-model="term"
        clearable
        :maxlength="100"
        size="large"
        :placeholder="t('work.placeholder')"
        prefix-icon="Search"
      />
      <div class="hint">
        {{ t('work.allSearch') }} <span>↑ ↓ {{ t('work.navTip') }}　↵ {{ t('work.open') }}</span>
      </div>
      <div ref="list" class="results" role="listbox" :aria-label="t('work.search')">
        <button
          v-for="(r, i) in results"
          :key="r.path"
          role="option"
          :aria-selected="i === active"
          :class="{ selected: i === active }"
          @click="go(r)"
          @mousemove="active = i"
        >
          <el-icon><component :is="r.icon" /></el-icon><strong>{{ r.title }}</strong>
          <small>{{ r.type }}</small>
        </button>
        <p v-if="pending">{{ t('common.loading') }}</p>
        <p v-else-if="failed">
          {{ t('work.failed') }} <el-button text @click="retry++">{{ t('work.retry') }}</el-button>
        </p>
        <p v-else-if="!results.length">{{ t('work.empty') }}</p>
      </div>
    </div>
  </el-dialog>
</template>
<script setup>
import { computed, ref, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useWorkspace } from '@/stores/workspace'
import { useAccess } from '@/stores/access'
import { useUserStore } from '@/stores/user'
import { labels, modules, pageTitle, groupFor } from '@/layout/navigation'
import api from '@/utils/api'

const ws = useWorkspace()
const user = useUserStore()
const access = useAccess()
const router = useRouter()
const { t } = useI18n()
const input = ref()
const list = ref()
const term = ref('')
const active = ref(0)
const remote = ref([])
const pending = ref(false)
const failed = ref(false)
const retry = ref(0)
const query = computed(() => term.value.trim().toLowerCase())
function open() {
  term.value = ''
  active.value = 0
  nextTick(() => input.value?.focus())
}
function shortcut(event) {
  if (
    !user.isAuthenticated ||
    event.isComposing ||
    !(event.metaKey || event.ctrlKey) ||
    event.key.toLowerCase() !== 'k'
  )
    return
  event.preventDefault()
  ws.searchOpen = true
}
onMounted(() => window.addEventListener('keydown', shortcut))
onBeforeUnmount(() => window.removeEventListener('keydown', shortcut))

const types = {
  case: ['caseItem', 'Document', '/ai-generation/testcases/'],
  defect: ['defectItem', 'Tickets', '/defects/'],
  plan: ['plan', 'Calendar', '/ai-generation/executions/'],
  review: ['reviewItem', 'CircleCheck', '/ai-generation/reviews/'],
  perf: ['perf', 'Odometer', '/performance-testing/scenarios/'],
  ui: ['uiCase', 'Monitor', '/ui-automation/test-cases'],
  app: ['appCase', 'Cellphone', '/app-automation/test-cases'],
  api: ['api', 'Connection', '/api-testing/interfaces']
}
const results = computed(() => {
  const q = query.value
  const paths = q ? Object.keys(labels) : [...new Set([...ws.prefs.favorites, ...ws.prefs.recent])]
  const pages = paths
    .filter((p) => !q || pageTitle(p, t).toLowerCase().includes(q) || p.includes(q))
    .map((path) => ({
      path,
      title: pageTitle(path, t),
      icon: groupFor(path)?.icon || 'House',
      type: t('work.navigation')
    }))
  if (!q) return pages
  const projects = access.projects
    .filter((p) => p.name.toLowerCase().includes(q) && modules[p.module])
    .map((p) => ({
      title: p.name,
      type: t(modules[p.module][0]) + ' · ' + t('work.project'),
      icon: 'FolderOpened',
      path: modules[p.module][1] + '?project=' + p.id + '&focus=project'
    }))
  const records = remote.value.map((r) => {
    const [key, icon, base] = types[r.kind]
    const suffix = { api: 'request', ui: 'focus', app: 'focus' }[r.kind]
    const path = suffix ? base + '?project=' + r.project + '&' + suffix + '=' + r.id : base + r.id
    return { title: r.title, type: t('work.' + key) + ' · ' + (r.code || '#' + r.id), icon, path }
  })
  return [...pages.slice(0, 5), ...records, ...projects, ...pages.slice(5)]
})
watch([query, () => ws.searchOpen, retry, () => access.projects], ([q, visible], _, onCleanup) => {
  active.value = 0
  remote.value = []
  failed.value = false
  pending.value = !!(visible && q)
  if (!pending.value) return
  const controller = new AbortController()
  const timer = setTimeout(async () => {
    try {
      const { data } = await api.get('/governance/search/', { params: { q }, signal: controller.signal })
      if (!controller.signal.aborted) remote.value = data.results
    } catch {
      if (!controller.signal.aborted) failed.value = true
    } finally {
      if (!controller.signal.aborted) pending.value = false
    }
  }, 240)
  onCleanup(() => {
    clearTimeout(timer)
    controller.abort()
  })
})
function move(delta) {
  const size = results.value.length
  if (!size) return
  active.value = (active.value + delta + size) % size
  list.value?.children[active.value]?.scrollIntoView({ block: 'nearest' })
}
function enter(e) {
  if (e.isComposing) return
  e.preventDefault()
  go(results.value[active.value])
}
function go(item) {
  if (!item) return
  ws.searchOpen = false
  router.push(item.path)
}
</script>
<style scoped>
.hint {
  display: flex;
  justify-content: space-between;
  color: #73839b;
  font-size: 12px;
  padding: 15px 3px 8px;
}
.results {
  max-height: 52vh;
  overflow: auto;
}
.results button {
  display: flex;
  align-items: center;
  gap: 12px;
  border: 0;
  width: 100%;
  background: white;
  padding: 13px 12px;
  text-align: left;
  color: #243753;
  border-radius: 8px;
  cursor: pointer;
  font: inherit;
}
.results .selected {
  background: #edf3ff;
  color: #2858df;
}
.results strong {
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.results small {
  margin-left: auto;
  flex: none;
  color: #697d98;
}
.results p {
  text-align: center;
  padding: 12px;
}
</style>
