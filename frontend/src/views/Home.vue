<template>
  <div class="workspace">
    <div class="welcome">
      <div>
        <h1>{{ t('work.' + greeting) }}{{ locale === 'zh-cn' ? '，' : ', ' }}{{ user.displayName }}</h1>
        <div class="date">{{ date }}　·　{{ t('work.personal') }}</div>
      </div>
      <div class="actions">
        <el-button
          :title="t('work.refresh')"
          :aria-label="t('work.refresh')"
          icon="Refresh"
          :loading="loading"
          @click="refresh()"
        />
        <el-button icon="Setting" @click="customize">{{ t('work.custom') }}</el-button>
      </div>
    </div>

    <el-alert v-if="error" type="error" :closable="false" show-icon>
      {{ t('work.failed') }} <el-button text @click="refresh()">{{ t('work.retry') }}</el-button>
    </el-alert>
    <section class="metrics" :aria-label="t('work.todo')" :aria-busy="loading">
      <button
        v-for="(item, key) in metrics"
        :key="key"
        class="metric"
        :style="{ '--accent': item.color }"
        :aria-pressed="data.kind === key"
        @click="load(key)"
      >
        <i
          ><el-icon><component :is="item.icon" /></el-icon
        ></i>
        <span
          >{{ t('work.' + key) }}<strong>{{ data.counts?.[key] ?? '—' }}</strong></span
        >
        <el-icon class="chevron"><ArrowRight /></el-icon>
      </button>
    </section>

    <div class="grid">
      <section class="panel tasks">
        <header>
          <h2>
            {{ t('work.todo') }} <span v-if="data.kind">{{ t('work.' + data.kind) }}</span>
          </h2>
          <el-pagination
            v-if="data.counts?.[data.kind] > 5"
            size="small"
            layout="prev, pager, next"
            :pager-count="5"
            :current-page="data.page"
            :total="data.counts[data.kind]"
            :page-size="5"
            @current-change="load(data.kind, $event)"
          />
        </header>
        <el-skeleton v-if="loading" :rows="4" animated />
        <div class="blank" v-else-if="!data.items?.length">
          <el-icon><CircleCheck /></el-icon>{{ t(error ? 'work.failed' : 'work.zero') }}
        </div>
        <router-link
          v-for="row in loading ? [] : data.items"
          :key="row.id"
          class="line task"
          :to="taskPath(row)"
        >
          <i :style="{ '--accent': metrics[data.kind].color }"
            ><el-icon><component :is="metrics[data.kind].icon" /></el-icon
          ></i>
          <div>
            <b>{{ row.title }}</b
            ><small>{{ context(row) }}</small>
          </div>
          <span class="priority" :class="row.priority">{{
            row.priority.startsWith('p') ? row.priority.toUpperCase() : t('work.' + row.priority)
          }}</span>
          <el-icon class="chevron"><ArrowRight /></el-icon>
        </router-link>
      </section>

      <section class="panel quick">
        <header>
          <h2>{{ t('work.shortcuts') }}</h2>
          <button class="text" @click="customize">{{ t('work.edit') }}</button>
        </header>
        <div class="tiles">
          <router-link v-for="path in prefs.favorites" :key="path" :to="path" :title="pageTitle(path, t)">
            <i
              ><el-icon><component :is="icons[path] || groupFor(path)?.icon || 'Star'" /></el-icon
            ></i>
            <b>{{ t(labels[path]) }}</b>
          </router-link>
        </div>
        <div v-if="!prefs.favorites.length" class="blank">{{ t('work.noFavorite') }}</div>
      </section>

      <section class="panel history">
        <header>
          <h2>{{ t('work.trend') }}</h2>
          <small>{{ t('work.week') }}</small>
        </header>
        <div class="legend">
          <span
            >{{ t('work.total') }} <b>{{ total }}</b></span
          ><span
            >{{ t('work.passed') }} <b>{{ passed }}</b></span
          >
        </div>
        <div class="chart" v-if="total">
          <div
            v-for="d in days"
            :key="d.day"
            :title="
              d.day + ' · ' + t('work.total') + ' ' + d.total + ' · ' + t('work.passed') + ' ' + d.passed
            "
          >
            <b>{{ d.total }}</b>
            <div class="columns">
              <div :style="{ height: (d.total / peak) * 100 + '%' }"></div>
              <div :style="{ height: (d.passed / peak) * 100 + '%' }"></div>
            </div>
            <small>{{ d.day.slice(5).replace('-', '/') }}</small>
          </div>
        </div>
        <div v-else class="blank">
          <el-icon><DataLine /></el-icon>{{ t(error ? 'work.failed' : 'work.noRuns') }}
        </div>
      </section>

      <section class="panel recent">
        <header>
          <h2>{{ t('work.recent') }}</h2>
          <button v-if="prefs.recent.length" class="text" @click="prefs.recent = []">
            {{ t('work.clear') }}
          </button>
        </header>
        <router-link class="line" v-for="path in prefs.recent.slice(0, 5)" :key="path" :to="path">
          <el-icon><Clock /></el-icon><b>{{ pageTitle(path, t) }}</b
          ><el-icon class="chevron"><ArrowRight /></el-icon>
        </router-link>
        <div class="blank" v-if="!prefs.recent.length">
          <el-icon><Clock /></el-icon>{{ t('work.noRecent') }}
        </div>
      </section>

      <section class="panel">
        <header>
          <h2>{{ t('work.automation') }}</h2>
          <small>{{ t('work.across') }}</small>
        </header>
        <router-link
          v-for="item in data.failures"
          :key="item.module + item.id"
          :to="failurePath(item)"
          class="line"
        >
          <el-icon color="#d34e58"><Warning /></el-icon>
          <b>{{ t(modules[item.module][0]) }} · {{ t('work.record') }} #{{ item.id }}</b>
          <small>{{ dayjs(item.created).format('MM-DD HH:mm') }}</small
          ><el-icon class="chevron"><ArrowRight /></el-icon>
        </router-link>
        <div v-if="!data.failures?.length" class="blank">
          <el-icon><CircleCheck /></el-icon>{{ t(error ? 'work.failed' : 'work.noFailures') }}
        </div>
      </section>
      <section class="panel">
        <header>
          <h2>{{ t('work.apps') }}</h2>
        </header>
        <div class="apps">
          <router-link v-for="g in groups" :key="g.title" :to="g.paths[0]"
            ><el-icon><component :is="g.icon" /></el-icon>{{ t(g.title) }}</router-link
          >
        </div>
      </section>
    </div>

    <el-dialog v-model="editing" :title="t('work.custom')" width="min(510px,94vw)" append-to-body>
      <label>{{ t('work.landing') }}</label>
      <el-select v-model="draft.landing" filterable class="setting">
        <el-option v-for="path in pages" :key="path" :label="pageTitle(path, t)" :value="path" />
      </el-select>
      <el-checkbox v-model="draft.tabs" style="display: flex; margin-bottom: 12px">{{
        t('work.tabs')
      }}</el-checkbox>
      <label>{{ t('work.arrange') }}</label>
      <el-select v-model="draft.favorites" multiple collapse-tags filterable class="setting">
        <el-option v-for="path in pages.slice(1)" :key="path" :label="pageTitle(path, t)" :value="path" />
      </el-select>
      <div class="order">
        <div v-for="(path, index) in draft.favorites" :key="path">
          <span>{{ pageTitle(path, t) }}</span>
          <el-button link icon="Top" :title="t('work.earlier')" :disabled="!index" @click="move(index, -1)" />
          <el-button
            link
            icon="Bottom"
            :title="t('work.later')"
            :disabled="index === draft.favorites.length - 1"
            @click="move(index, 1)"
          />
          <el-button link icon="Close" :title="t('work.unstar')" @click="draft.favorites.splice(index, 1)" />
        </div>
      </div>
      <template #footer>
        <el-button @click="editing = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" @click="save">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { useI18n } from 'vue-i18n'
import dayjs from 'dayjs'
import { useAccess } from '@/stores/access'
import { useUserStore } from '@/stores/user'
import { useWorkspace } from '@/stores/workspace'
import { useProjectPicker } from '@/composables/useProjectPicker'
import { labels, modules, groups, groupFor, pageTitle } from '@/layout/navigation'
import api from '@/utils/api'

const { t, locale } = useI18n()
const user = useUserStore()
const access = useAccess()
const ws = useWorkspace()
const prefs = computed(() => ws.prefs)
const now = new Date()
const greeting = now.getHours() < 12 ? 'morning' : now.getHours() < 18 ? 'day' : 'evening'
const date = computed(() =>
  now.toLocaleDateString(locale.value, { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' })
)
const metrics = {
  case: { icon: 'DocumentChecked', color: '#3864e9' },
  review: { icon: 'ChatLineSquare', color: '#8056d8' },
  defect: { icon: 'Warning', color: '#dc614c' },
  verify: { icon: 'RefreshRight', color: '#098979' }
}
const icons = {
  '/ai-generation/testcases/create': 'DocumentAdd',
  '/defects/create': 'CirclePlus',
  '/ai-generation/executions': 'VideoPlay',
  '/ai-generation/requirement-analysis': 'MagicStick'
}
const editing = ref(false)
const draft = ref({})
const pages = ['/home', ...Object.keys(labels).filter((p) => p !== '/home')]
function customize() {
  draft.value = {
    tabs: prefs.value.tabs,
    landing: prefs.value.landing,
    favorites: [...prefs.value.favorites]
  }
  editing.value = true
}
function move(index, delta) {
  const list = draft.value.favorites
  list.splice(index + delta, 0, list.splice(index, 1)[0])
}
function save() {
  Object.assign(prefs.value, draft.value)
  editing.value = false
}

const data = ref({})
const error = ref(false)
const loading = ref(false)
const project = ref(null)
const projects = computed(() => access.projects.filter((p) => p.module === 'projects'))
useProjectPicker('projects', project, projects, () => load())
let controller
async function load(kind, page = 1) {
  controller?.abort()
  controller = new AbortController()
  const { signal } = controller
  loading.value = true
  error.value = false
  try {
    const res = await api.get('/governance/workspace/', {
      params: { project: project.value, kind, page },
      signal
    })
    if (!signal.aborted) data.value = res.data
  } catch {
    if (!signal.aborted) {
      error.value = true
      data.value = {}
    }
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
function refresh() {
  load(data.value.kind, data.value.page)
}
watch(
  () => access.projects,
  () => {
    if (project.value && !ws.project('projects', project.value)) project.value = null
    load()
  },
  { immediate: true }
)
onBeforeUnmount(() => controller?.abort())

const days = computed(() =>
  Array.from({ length: 7 }, (_, i) => {
    const day = dayjs(data.value.first_day).add(i, 'day').format('YYYY-MM-DD')
    return data.value.trend?.find((d) => d.day === day) || { day, total: 0, passed: 0 }
  })
)
const total = computed(() => days.value.reduce((n, d) => n + d.total, 0))
const passed = computed(() => days.value.reduce((n, d) => n + d.passed, 0))
const peak = computed(() => Math.max(1, ...days.value.map((d) => d.total)))

function context(row) {
  if (data.value.kind !== 'review') return row.context
  return row.context ? dayjs(row.context).format('YYYY-MM-DD HH:mm') : t('work.noDeadline')
}
function taskPath(row) {
  if (data.value.kind === 'case') return '/ai-generation/executions/' + row.plan + '?case=' + row.id
  if (data.value.kind === 'review') return '/ai-generation/reviews/' + row.id
  return '/defects/' + row.id
}
function failurePath(row) {
  if (row.module === 'perf') return '/performance-testing/executions/' + row.id
  const paths = {
    api: '/api-testing/reports',
    ui: '/ui-automation/executions',
    app: '/app-automation/executions'
  }
  return { path: paths[row.module], query: { project: row.project, focus: row.id } }
}
</script>

<style scoped>
.workspace {
  max-width: 1620px;
  margin: auto;
  padding: 27px clamp(18px, 2.4vw, 42px) 38px;
  color: #1b2b45;
  --border: #e2e8f2;
}
.welcome,
.panel header,
.line,
.metric,
.actions,
.legend,
.order > div {
  display: flex;
  align-items: center;
}
.welcome,
.panel header {
  justify-content: space-between;
  gap: 12px;
}
.welcome {
  margin-bottom: 24px;
  flex-wrap: wrap;
}
h1,
h2 {
  margin: 0;
  font-weight: 650;
}
h1 {
  font-size: 25px;
  letter-spacing: -0.4px;
  overflow-wrap: anywhere;
}
h2 {
  font-size: 16px;
}
.date,
small {
  color: #73829a;
  font-size: 13px;
}
.date {
  margin-top: 8px;
}
.workspace button {
  cursor: pointer;
}
.metrics,
.grid,
.tiles,
.apps {
  display: grid;
  gap: 18px;
}
.metrics {
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin-bottom: 20px;
}
.metric,
.panel {
  border: 1px solid var(--border);
  background: #fff;
  border-radius: 13px;
  box-shadow: 0 2px 5px #20345104;
}
.metric {
  padding: 21px 19px;
  gap: 16px;
  color: #586984;
  font: inherit;
  text-align: left;
  transition: border-color 0.15s;
}
.metric[aria-pressed='true'],
.metric:hover {
  border-color: var(--accent);
  box-shadow: 0 3px 11px #285bea0c;
}
.metric strong {
  display: block;
  font: 650 28px/1.16 system-ui;
  color: #172742;
  margin-top: 5px;
}
.metric .chevron,
.recent .chevron {
  margin-left: auto;
}
.chevron {
  color: #99a9c0;
}
.metric > i:first-child,
.tiles i:first-child,
.task > i:first-child {
  background: color-mix(in srgb, var(--accent, #4264de) 10%, white);
  color: var(--accent, #4264de);
  display: grid;
  place-items: center;
  width: 46px;
  height: 46px;
  font-size: 23px;
  border-radius: 13px;
  flex: none;
}
.grid {
  grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr);
  align-items: stretch;
}
.panel {
  min-width: 0;
  padding: 19px 22px;
  overflow: hidden;
}
.panel header {
  min-height: 32px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
h2 span {
  font-size: 12px;
  font-weight: 500;
  margin-left: 9px;
  padding: 4px 8px;
  background: #eff4ff;
  color: #345fdc;
  border-radius: 6px;
}
.text {
  font-size: 13px;
  border: 0;
  background: transparent;
  color: #3862dd;
  padding: 5px;
}
.workspace a {
  text-decoration: none;
  color: inherit;
}
.line {
  gap: 13px;
  min-height: 42px;
  border-top: 1px solid #f0f2f7;
}
.line div,
.line b,
.tiles b {
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.line b,
.tiles b {
  font-weight: 500;
  display: block;
}
.line:hover,
.apps a:hover,
.tiles a:hover {
  color: #285ae6;
  background: #f7f9ff;
}
.task {
  padding: 11px 0;
}
.task > i:first-child,
.tiles i:first-child {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  font-size: 18px;
}
.task small {
  display: block;
  margin-top: 4px;
  font-size: 12px;
}
.priority {
  margin-left: auto;
  font-size: 12px;
  border-radius: 5px;
  padding: 3px 8px;
  background: #eaf0fb;
  color: #4661a1;
  flex: none;
}
.high,
.p1 {
  color: #ae610e;
  background: #fff3db;
}
.critical,
.urgent,
.p0 {
  background: #ffe9ea;
  color: #bf353c;
}
.blank {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  min-height: 132px;
  color: #7e8ca4;
  font-size: 13px;
  text-align: center;
}
.blank .el-icon {
  font-size: 32px;
  color: #9daeca;
}
.tiles {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  max-height: 330px;
  overflow: auto;
}
.tiles a,
.apps a {
  display: flex;
  gap: 9px;
  align-items: center;
  font-size: 13px;
}
.tiles a {
  padding: 12px 9px;
  border: 1px solid #e8edf6;
  border-radius: 9px;
}
.tiles a:nth-child(3n + 2) {
  --accent: #cc6249;
}
.tiles a:nth-child(3n) {
  --accent: #8056d8;
}
.apps {
  grid-template-columns: 1fr 1fr;
  gap: 9px;
}
.apps a {
  padding: 4px;
}
.apps .el-icon,
.recent .line > .el-icon:first-child {
  color: #647fa8;
}
.legend {
  gap: 20px;
  color: #6e7c96;
  font-size: 13px;
}
.legend span:before {
  content: '';
  display: inline-block;
  width: 9px;
  height: 9px;
  border-radius: 2px;
  background: #5078ed;
  margin-right: 6px;
}
.legend span + span:before {
  background: #29b59b;
}
.chart {
  display: flex;
  gap: 4px;
  justify-content: space-around;
  text-align: center;
  margin-top: 16px;
  font-size: 12px;
}
.columns {
  height: 100px;
  display: flex;
  gap: 3px;
  align-items: end;
  margin: 6px 0;
  border-bottom: 1px solid var(--border);
  justify-content: center;
}
.columns div {
  width: clamp(7px, 1vw, 16px);
  border-radius: 3px 3px 0 0;
  background: #5078ed;
}
.columns div + div {
  background: #29b59b;
}
.setting {
  display: block;
  margin: 8px 0 18px;
}
.order {
  max-height: 38vh;
  overflow: auto;
}
.order > div {
  padding: 8px;
  gap: 7px;
  border-bottom: 1px solid #edf0f7;
}
.order span {
  margin-right: auto;
}
@media (max-width: 1200px) {
  .metric {
    padding: 15px 12px;
    gap: 10px;
  }
  .grid {
    grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr);
  }
  .tiles a {
    flex-direction: column;
  }
  .tiles b {
    max-width: 100%;
  }
  .panel {
    padding: 16px;
  }
  .metrics,
  .grid {
    gap: 12px;
  }
}
@media (max-width: 1020px) {
  .metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 760px) {
  .grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .workspace {
    padding: 16px 12px;
  }
  .metric .chevron {
    display: none;
  }
  .metric strong {
    font-size: 22px;
  }
  .metric > i:first-child {
    width: 32px;
    height: 32px;
    font-size: 18px;
    border-radius: 8px;
  }
  .metric {
    font-size: 12px;
  }
  .tiles {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .welcome {
    margin-bottom: 16px;
  }
  h1 {
    font-size: 20px;
  }
  .panel {
    padding: 14px;
  }
  .chart small {
    font-size: 11px;
  }
}
</style>
