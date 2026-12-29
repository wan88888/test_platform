<template>
  <main class="center">
    <header>
      <div>
        <h1>{{ t(inbox ? 'center.notifications' : 'center.tasks') }}</h1>
        <small>{{
          inbox ? t('center.history') : t('center.cadence', { seconds: center.options?.interval || 15 })
        }}</small>
      </div>
      <div class="actions">
        <el-button v-if="inbox" :disabled="!center.unread.length" @click="markAll">{{
          t('center.markAll')
        }}</el-button>
        <el-button :loading="loading" @click="center.refresh()">{{ t('center.refresh') }}</el-button>
        <el-button @click="router.push('/center/preferences')">{{ t('center.preferences') }}</el-button>
      </div>
    </header>
    <el-alert
      v-if="center.unavailable || failed"
      :title="t('center.loadError')"
      type="error"
      :closable="false"
    />
    <section>
      <div class="filters">
        <el-input v-model="search" clearable maxlength="100" :placeholder="t('center.search')" />
        <el-select
          v-model="kind"
          clearable
          :placeholder="t('center.allKinds')"
          :aria-label="t('center.allKinds')"
        >
          <el-option
            v-for="value in kinds"
            :key="value"
            :value="value"
            :label="t('center.kinds.' + value)"
          />
        </el-select>
        <el-select v-if="!inbox" v-model="scope" :aria-label="t('center.scope')">
          <el-option
            v-for="value in ['mine', 'all']"
            :key="value"
            :value="value"
            :label="t('center.scopeLabels.' + value)"
          />
        </el-select>
        <el-checkbox v-else v-model="onlyUnread"
          >{{ t('center.unread') }} ({{ center.unread.length }})</el-checkbox
        >
      </div>
      <nav v-if="!inbox" class="states">
        <button
          v-for="value in statuses"
          :key="value"
          :aria-pressed="status === value"
          @click="filter(value)"
        >
          {{ t('center.' + value) }}
        </button>
      </nav>
      <div v-loading="loading && !rows.length">
        <button
          v-for="row in rows"
          :key="row.key"
          class="task-row"
          :class="{ unread: inbox && !row.read }"
          @click="open(row)"
        >
          <span class="glyph" :class="row.status"
            ><el-icon><component :is="icons[row.kind]" /></el-icon
          ></span>
          <span class="task-name">
            <strong>{{ row.title }}</strong>
            <small>{{ t('center.kinds.' + row.kind) }} #{{ row.id }} · {{ projectName(row) }}</small>
          </span>
          <span v-if="!inbox" class="progress">
            <el-progress
              v-if="active(row)"
              :percentage="percent(row)"
              :indeterminate="row.progress == null"
              :show-text="row.progress != null"
            />
            <small v-if="row.total">{{ t('center.counts', row) }}</small>
            <small v-else-if="!active(row) && row.finished"
              >{{
                Math.max(0, Math.round((Date.parse(row.finished) - Date.parse(row.created)) / 1000))
              }}
              s</small
            >
          </span>
          <b :class="row.status">{{ t('center.' + row.status) }}</b>
          <time>{{ date((inbox && row.finished) || row.created) }}</time>
          <el-icon><ArrowRight /></el-icon>
        </button>
        <el-empty v-if="!rows.length && !loading && !failed" :description="t('center.empty')" />
      </div>
      <el-pagination
        v-if="!inbox && total > 20"
        v-model:current-page="page"
        :total="total"
        :page-size="20"
        :pager-count="5"
        layout="prev,pager,next"
      />
    </section>
    <TaskDrawer
      v-if="route.query.task"
      :key="route.query.task"
      :task="String(route.query.task)"
      @close="select(null)"
    />
  </main>
</template>

<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import dayjs from 'dayjs'
import api from '@/utils/api'
import { useCenter, kinds, active } from '@/stores/center'
import { useAccess } from '@/stores/access'
import TaskDrawer from './TaskDrawer.vue'

const route = useRoute()
const router = useRouter()
const center = useCenter()
const access = useAccess()
const { t } = useI18n()
const icons = {
  api: 'Connection',
  ui: 'Monitor',
  suite: 'Files',
  browser: 'MagicStick',
  app: 'Cellphone',
  perf: 'Odometer',
  ai: 'EditPen',
  analysis: 'Document'
}
const statuses = ['all', 'running', 'pending', 'failed', 'completed', 'stopped']
const inbox = computed(() => route.name === 'CenterNotifications')
const status = computed(() => (statuses.includes(route.query.status) ? route.query.status : 'all'))
const scope = ref('')
const kind = ref('')
const search = ref('')
const onlyUnread = ref(false)
const page = ref(1)
const total = ref(0)
const results = ref([])
const loading = ref(false)
const failed = ref(false)
const rows = computed(() =>
  inbox.value
    ? center.notices.filter(
        (item) =>
          (!onlyUnread.value || !item.read) &&
          (!kind.value || item.kind === kind.value) &&
          item.title.toLowerCase().includes(search.value.trim().toLowerCase())
      )
    : results.value
)

function projectName(row) {
  const mod = { ai: 'projects', analysis: 'projects', browser: 'ui', suite: 'ui' }[row.kind] || row.kind
  return access.projects.find((p) => p.module === mod && p.id === row.project)?.name || '—'
}
function date(value) {
  return dayjs(value).format('YYYY-MM-DD HH:mm:ss')
}
function percent(row) {
  return Math.min(100, Math.max(0, row.progress ?? (row.status === 'pending' ? 0 : 65)))
}
function filter(value) {
  router.replace({ query: { ...route.query, status: value === 'all' ? undefined : value } })
}
function select(task) {
  router.replace({ query: { ...route.query, task: task || undefined } })
}
function open(row) {
  if (inbox.value && !row.read) center.refresh('post', { keys: [row.key] })
  select(row.key)
}
function markAll() {
  center.refresh('post', { keys: center.unread.map((item) => item.key) })
}

let version = 0,
  timer
async function load() {
  clearTimeout(timer)
  if (inbox.value || !scope.value) return
  const current = ++version
  loading.value = true
  try {
    const { data } = await api.get('/governance/center/', {
      params: {
        q: search.value.trim() || undefined,
        kind: kind.value || undefined,
        scope: scope.value,
        status: status.value === 'all' ? undefined : status.value,
        page: page.value
      }
    })
    if (current !== version) return
    total.value = data.count
    results.value = data.results
    failed.value = false
    if (!data.results.length && page.value > 1) page.value = Math.max(1, Math.ceil(data.count / 20))
  } catch {
    if (current === version) {
      failed.value = true
      results.value = []
    }
  } finally {
    if (current === version) loading.value = false
  }
}
watch(
  [() => center.options?.scope, () => route.name, () => route.query.mine],
  () => {
    scope.value =
      route.query.mine === '1'
        ? 'mine'
        : center.options?.scope || (center.unavailable ? 'mine' : '')
  },
  { immediate: true }
)
watch(
  [scope, kind, status, search, inbox],
  () => {
    version++
    page.value = 1
    clearTimeout(timer)
    results.value = []
    loading.value = false
    failed.value = false
    timer = setTimeout(load, search.value ? 250 : 0)
  },
  { immediate: true }
)
watch(page, load)
watch(
  () => center.tick,
  () => {
    if (!scope.value) scope.value = 'mine'
    if (!loading.value) load()
  }
)
onBeforeUnmount(() => {
  version++
  clearTimeout(timer)
})
</script>

<style scoped>
.center {
  max-width: 1380px;
  margin: auto;
  padding: 28px clamp(12px, 3vw, 44px);
  color: #192f50;
}
header,
.filters,
.states,
.task-row,
.actions {
  display: flex;
  align-items: center;
  gap: 12px;
}
header {
  justify-content: space-between;
  flex-wrap: wrap;
  margin-bottom: 22px;
}
h1 {
  font-size: 24px;
  margin: 0 0 6px;
}
small,
time {
  color: #64748b;
  font-size: 13px;
  font-weight: 400;
}
.actions {
  gap: 6px;
  flex-wrap: wrap;
}
.actions button {
  margin: 0;
}
section {
  background: white;
  border: 1px solid #e4e9f1;
  border-radius: 14px;
  overflow: hidden;
}
.filters {
  padding: 20px;
  flex-wrap: wrap;
}
.filters .el-select {
  width: 162px;
}
.filters .el-input {
  width: min(320px, 100%);
}
.states {
  overflow-x: auto;
  padding: 0 20px;
  gap: 24px;
}
button {
  cursor: pointer;
  font: inherit;
}
.states button {
  white-space: nowrap;
  padding: 0 0 13px;
  background: none;
  color: #52637d;
  border: none;
  border-bottom: 3px solid transparent;
  font-size: 14px;
}
.states [aria-pressed='true'] {
  color: #315de1;
  border-color: currentColor;
  font-weight: 600;
}
.task-row {
  width: 100%;
  padding: 19px 22px;
  border: 0;
  border-top: 1px solid #edf0f6;
  text-align: left;
  color: inherit;
  font-size: 14px;
  background: white;
  gap: 18px;
}
.task-row:hover {
  background: #f7faff;
}
.unread {
  box-shadow: inset 3px 0 #406bfd;
  background: #f4f8ff;
}
.glyph {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 12px;
  font-size: 20px;
  flex: none;
}
.task-name {
  display: grid;
  gap: 6px;
  flex: 1;
  min-width: 0;
}
.task-name > * {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.progress {
  width: 20%;
  display: grid;
  gap: 5px;
}
b {
  padding: 5px 10px;
  font-size: 12px;
  border-radius: 8px;
}
.failed {
  background: #fff0f1;
  color: #bb3644;
}
.running {
  background: #ebf2ff;
  color: #345fce;
}
.pending,
.stopped {
  background: #eff2f6;
  color: #52627c;
}
.completed {
  background: #e6f7f1;
  color: #13785c;
}
.el-pagination {
  justify-content: center;
  padding: 14px 0;
}
@media (max-width: 850px) {
  .filters {
    padding: 14px;
    gap: 6px;
  }
  .filters .el-select {
    flex: 1;
    min-width: 120px;
  }
  .filters .el-input {
    width: 100%;
  }
  .task-row {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) auto;
    gap: 9px;
    padding: 14px;
  }
  .task-row > .el-icon {
    display: none;
  }
  .progress,
  time {
    grid-column: 2 / 4;
    width: auto;
  }
  b {
    grid-column: 3;
    grid-row: 1;
  }
  .states {
    gap: 15px;
    padding: 0 12px;
  }
}
</style>
