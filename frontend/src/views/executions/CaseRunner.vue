<template>
  <div class="runner" @paste="paste">
    <header>
      <el-button icon="ArrowLeft" :disabled="busy" @click="emit('exit', row.id)">{{
        t('flow.back')
      }}</el-button>
      <strong>{{ plan }} / {{ run.name }}</strong>
      <span>{{ run.progress.tested || 0 }} / {{ run.progress.total }}</span>
      <el-progress :percentage="run.progress.progress" :stroke-width="7" />
    </header>
    <div class="panes">
      <aside>
        <div class="filters">
          <el-input v-model="query" clearable :placeholder="t('flow.find')" prefix-icon="Search" />
          <el-select v-model="filter" :disabled="busy">
            <el-option
              v-for="key in ['all', ...statuses]"
              :key="key"
              :label="
                (key !== 'all' ? t('execution.' + key) : t('flow.all')) +
                ' · ' +
                (key !== 'all' ? run.progress[key] : run.progress.total)
              "
              :value="key"
            />
          </el-select>
        </div>
        <div class="queue">
          <button
            v-for="item in visible"
            :key="item.id"
            :aria-current="item.id === row.id"
            :disabled="busy"
            @click="current = item.id"
          >
            <span class="dot" :class="item.status" />
            <span
              ><small
                >TC-{{ item.testcase_id }} · {{ t('execution.' + item.status) }}
                {{ dirty(item) ? '●' : '' }}</small
              >
              {{ item.testcase }}</span
            >
          </button>
          <el-empty v-if="!visible.length" :image-size="55" :description="t('flow.noMatches')" />
        </div>
      </aside>
      <main v-loading="loading" ref="panel">
        <el-result v-if="failed" icon="warning" :title="t('work.failed')">
          <template #extra
            ><el-button @click="load">{{ t('work.retry') }}</el-button></template
          >
        </el-result>
        <template v-if="info">
          <div class="sheet">
            <div class="meta">
              <small
                >TC-{{ info.id }} · {{ info.project }} {{ info.version ? ' / ' + info.version : '' }}</small
              >
              <el-button link type="primary" icon="Clock" @click="emit('history', row)">{{
                t('execution.executionHistory')
              }}</el-button>
            </div>
            <h2>{{ info.title }}</h2>
            <p v-if="info.description">{{ info.description }}</p>
            <h4>{{ t('flow.pre') }}</h4>
            <p>{{ info.preconditions || '—' }}</p>
            <div class="steps">
              <b>{{ t('flow.steps') }}</b
              ><b>{{ t('flow.expected') }}</b>
              <template v-for="step in info.details" :key="step.number">
                <span>{{ step.number }}. {{ step.action }}</span
                ><span>{{ step.expected || '—' }}</span>
              </template>
              <template v-if="!info.details.length"
                ><span>{{ info.steps || '—' }}</span
                ><span>{{ info.expected_result || '—' }}</span></template
              >
            </div>
            <p v-if="info.details.length && info.expected_result">
              {{ t('flow.expected') }} · {{ info.expected_result }}
            </p>
            <div v-for="bug in detail.linked_defects" :key="bug.id" class="bug">
              <router-link :to="'/defects/' + bug.id">{{ bug.code }} · {{ bug.title }}</router-link>
              <el-tag size="small">{{ label(bug.status) }}</el-tag>
              <el-button
                v-if="bug.status === 'resolved' && permitted"
                link
                type="primary"
                :disabled="busy"
                @click="target = target === bug.id ? null : bug.id"
                >{{ target === bug.id ? t('flow.cancelRetest') : t('flow.retest') }}</el-button
              >
            </div>
            <el-alert
              v-if="regression"
              type="warning"
              :closable="false"
              :title="t('flow.regression', { code: regression.code })"
            />
            <el-alert
              v-if="regression && !mayVerify"
              :title="t('flow.verifier')"
              type="info"
              :closable="false"
            />
            <div class="inputs">
              <label
                >{{ t('flow.actual')
                }}<el-input
                  v-model="row.actual_result"
                  class="actual"
                  type="textarea"
                  :rows="3"
                  :disabled="locked"
              /></label>
              <label
                >{{ t('execution.comments')
                }}<el-input v-model="row.comments" type="textarea" :rows="3" :disabled="locked"
              /></label>
            </div>
            <div class="attachments">
              <input
                hidden
                ref="upload"
                type="file"
                multiple
                @change="chooseFiles"
              />
              <el-button :disabled="locked" icon="Paperclip" @click="upload.click()">{{
                t('flow.upload')
              }}</el-button>
              <small>{{ t('flow.paste') }}</small>
              <el-tag
                v-for="(file, index) in row.files"
                :key="index"
                :closable="!locked"
                @close="row.files.splice(index, 1)"
                >{{ file.name }}</el-tag
              >
            </div>
            <div class="attachments" v-if="evidence.length">
              <small>{{ t('flow.evidence') }}</small>
              <el-link
                v-for="file in evidence"
                :key="file.id"
                type="primary"
                @click="downloadEvidence(file)"
                >{{ file.name }}</el-link
              >
            </div>
            <el-alert v-if="!permitted" :closable="false" :title="t('flow.readOnly')" />
          </div>
          <footer>
            <div class="choices">
              <button
                v-for="key in outcomes"
                :key="key"
                :class="key"
                :aria-pressed="row.status === key"
                :disabled="locked"
                @click="row.status = key"
              >
                {{ t('execution.' + key) }}
              </button>
            </div>
            <div class="actions">
              <el-button v-if="!regression" type="danger" plain :disabled="locked" @click="prepare">{{
                t('flow.report')
              }}</el-button>
              <el-button
                v-if="regression"
                type="primary"
                :loading="busy"
                :disabled="
                  locked ||
                  (row.status === 'passed' && !mayVerify) ||
                  !['passed', 'failed'].includes(row.status)
                "
                @click="save('regression')"
              >
                {{ row.status === 'passed' ? t('flow.verify') : t('flow.reopen') }}
              </el-button>
              <template v-else>
                <el-button :disabled="locked || !dirty(row)" @click="save('save')">{{
                  t('common.save')
                }}</el-button>
                <el-button
                  type="primary"
                  :disabled="locked || row.status === 'untested'"
                  @click="save('next')"
                  >{{ t('flow.next') }}</el-button
                >
              </template>
            </div>
          </footer>
        </template>
      </main>
    </div>
    <el-dialog
      v-model="reporting"
      :title="t('flow.report')"
      width="min(540px,95vw)"
      append-to-body
      :close-on-click-modal="false"
      :show-close="!busy"
      :close-on-press-escape="!busy"
    >
      <template v-if="info">
        <p>{{ info.project }} · {{ info.version || '—' }} · {{ plan }} / TC-{{ info.id }}</p>
        <el-form label-position="top" :disabled="busy">
          <el-form-item :label="t('flow.title')" required
            ><el-input v-model="draft.title" maxlength="300"
          /></el-form-item>
          <div class="inputs">
            <el-form-item :label="t('flow.severity')"
              ><el-select v-model="draft.severity">
                <el-option
                  v-for="s in severityOptions"
                  :key="s.value"
                  :label="label(s.value)"
                  :value="s.value"
                /> </el-select
            ></el-form-item>
            <el-form-item :label="t('flow.priority')"
              ><el-select v-model="draft.priority">
                <el-option
                  v-for="p in priorityOptions"
                  :key="p.value"
                  :label="p.label"
                  :value="p.value"
                /> </el-select
            ></el-form-item>
          </div>
          <el-form-item :label="t('flow.actual')"
            ><el-input type="textarea" v-model="row.actual_result"
          /></el-form-item>
          <el-form-item :label="t('flow.extra')"
            ><el-input type="textarea" v-model="draft.description"
          /></el-form-item>
          <el-checkbox-group v-model="draft.evidence">
            <el-checkbox v-for="file in evidence" :key="file.id" :label="file.id">{{
              file.name
            }}</el-checkbox>
          </el-checkbox-group>
          <p v-if="row.files?.length">{{ row.files.map((f) => f.name).join(' · ') }}</p>
          <el-alert
            type="info"
            :closable="false"
            :title="t('flow.prefill', { status: t('execution.' + reportStatus) })"
          />
        </el-form>
      </template>
      <template #footer>
        <el-button :disabled="busy" @click="reporting = false">{{ t('common.cancel') }}</el-button>
        <el-button
          type="primary"
          :loading="busy"
          :disabled="!draft.title.trim() || !permitted"
          @click="save('report')"
          >{{ t('flow.submit') }}</el-button
        >
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, ref, watch, nextTick, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useUserStore } from '@/stores/user'
import { useAccess } from '@/stores/access'
import { severityOptions, priorityOptions, statusOptions, getOptionLabel } from '@/views/defects/options'
import { downloadEvidence, saveExecution } from '@/utils/executionEvidence'
import api from '@/utils/api'

const props = defineProps({ run: Object, plan: String, startId: Number, saved: Object, dirty: Function })
const emit = defineEmits(['saved', 'history', 'exit', 'busy'])
const { t, locale } = useI18n()
const label = (key) =>
  locale.value === 'zh-cn'
    ? getOptionLabel([...severityOptions, ...statusOptions], key)
    : key.replaceAll('_', ' ')
const access = useAccess()
const user = useUserStore()
const route = useRoute()
const query = ref('')
const filter = ref('all')
const statuses = ['untested', 'failed', 'blocked', 'retest', 'passed']
const current = ref(props.startId)
const detail = ref(null)
const target = ref(null)
const busy = ref(false)
const loading = ref(false)
const failed = ref(false)
const panel = ref()
const upload = ref()
const draft = ref({ title: '' })
const reporting = ref(false)
const row = computed(() => props.run.run_cases.find((r) => r.id === current.value))
const visible = computed(() =>
  props.run.run_cases.filter(
    (r) =>
      (filter.value === 'all' || props.saved[r.id].status === filter.value) &&
      ('TC-' + r.testcase_id + ' ' + r.testcase).toLowerCase().includes(query.value.trim().toLowerCase())
  )
)
const info = computed(() => detail.value?.case_info)
const evidence = computed(() => detail.value?.history.flatMap((h) => h.attachments) || [])
const regression = computed(() =>
  detail.value?.linked_defects.find((b) => b.status === 'resolved' && b.id === target.value)
)
const mayVerify = computed(
  () => access.can('projects', props.run.project, 'edit') || regression.value?.reporter_id === user.user?.id
)
const outcomes = computed(() =>
  regression.value ? ['passed', 'failed'] : ['passed', 'failed', 'blocked', 'retest']
)
const permitted = computed(() => access.can('projects', props.run.project, 'run'))
const locked = computed(() => busy.value || !permitted.value)
const reportStatus = computed(() => (row.value.status === 'blocked' ? 'blocked' : 'failed'))
let generation = 0
async function load() {
  const request = ++generation
  const item = row.value
  loading.value = true
  failed.value = false
  detail.value = null
  target.value = null
  panel.value.scrollTop = 0
  try {
    const { data } = await api.get('/executions/run_cases/' + item.id + '/')
    if (request !== generation) return
    detail.value = data
    if (!props.dirty(item)) emit('saved', item, data, props.run)
    if (item.id === Number(route.query.case)) target.value = Number(route.query.regression)
    await nextTick()
    document.querySelector('.queue [aria-current="true"]')?.scrollIntoView({ block: 'nearest' })
  } catch {
    if (request === generation) failed.value = true
  } finally {
    if (request === generation) loading.value = false
  }
}
watch(current, load)
watch([filter, query], () => {
  if (!busy.value && visible.value.length && !visible.value.includes(row.value))
    current.value = visible.value[0].id
})
onMounted(() => {
  panel.value.closest('.stage-body')?.scrollTo(0, 0)
  load()
})
function paste(event) {
  if (locked.value || !info.value || reporting.value || !event.clipboardData) return
  const images = [...event.clipboardData.files].filter((f) => f.type.startsWith('image/'))
  if (images.length) {
    event.preventDefault()
    addFiles(images)
  }
}
function chooseFiles(event) {
  addFiles(event.target.files)
  event.target.value = ''
}

function addFiles(files) {
  if (locked.value) return
  const list = (row.value.files ||= [])
  for (const file of files) {
    if (list.length >= 10 || file.size > 10 * 1024 * 1024) return ElMessage.warning(t('flow.limit'))
    list.push(file)
  }
}
function prepare() {
  draft.value = {
    title: info.value.title.slice(0, 300),
    description: '',
    priority: { critical: 'p0', high: 'p1', medium: 'p2', low: 'p3' }[info.value.priority],
    severity: 'major',
    evidence: detail.value.history[0]?.attachments.map((f) => f.id) || []
  }
  reporting.value = true
}
async function save(action) {
  if (locked.value || !info.value) return
  const item = row.value
  const matches = new Set(visible.value.map((r) => r.id))
  const next = props.run.run_cases.slice(props.run.run_cases.indexOf(item) + 1).find((r) => matches.has(r.id))
  const values = { status: item.status, actual_result: item.actual_result, comments: item.comments }
  let endpoint
  if (action === 'report') {
    endpoint = '/defects/defects/from-execution/'
    Object.assign(values, draft.value, { run_case_id: item.id, status: reportStatus.value })
  }
  if (action === 'regression') {
    const bug = regression.value
    if (!bug) return
    const confirmed = await ElMessageBox.confirm(
      bug.code + ' · ' + (item.status === 'passed' ? t('flow.verify') : t('flow.reopen')),
      t('flow.retest'),
      { confirmButtonText: t('common.confirm'), cancelButtonText: t('common.cancel') }
    ).catch(() => false)
    if (!confirmed) return
    endpoint = '/defects/defects/' + bug.id + '/regression/'
    values.run_case_id = item.id
  }
  busy.value = true
  emit('busy', item.id)
  try {
    const data = await saveExecution(item, values, endpoint)
    detail.value = endpoint ? data.result : data
    emit('saved', item, detail.value, props.run)
    reporting.value = false
    target.value = null
    ElMessage.success((data.code ? data.code + ' · ' : '') + t('execution.statusUpdateSuccess'))
    if (action === 'next') {
      if (next) current.value = next.id
      else ElMessage.info(t('flow.end'))
    }
  } catch (error) {
    const body = error.response?.data
    ElMessage.error(body?.detail || body?.file || body?.files?.[0] || t('execution.statusUpdateFailed'))
  } finally {
    busy.value = false
    emit('busy', null)
  }
}
</script>

<style scoped>
.runner {
  display: flex;
  flex-direction: column;
  gap: 14px;
  color: #233451;
  height: calc(100dvh - 155px);
  min-height: 540px;
}
header,
.meta,
.bug,
footer,
.actions,
.attachments,
.choices {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
header strong {
  margin-right: auto;
}
header .el-progress {
  width: 190px;
}
.panes {
  display: grid;
  grid-template-columns: minmax(230px, 25%) minmax(0, 1fr);
  gap: 16px;
  min-height: 0;
  flex: 1;
}
aside,
main {
  border: 1px solid #dde5f0;
  border-radius: 12px;
  background: white;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.filters {
  display: grid;
  gap: 10px;
  padding: 16px;
  border-bottom: 1px solid #edf1f7;
}
.queue,
main {
  overflow-y: auto;
}
.queue button {
  padding: 14px 16px;
  background: white;
  border: 0;
  border-left: 3px solid transparent;
  text-align: left;
  display: flex;
  gap: 10px;
  cursor: pointer;
  width: 100%;
  line-height: 1.6;
  color: inherit;
  overflow-wrap: anywhere;
}
.queue button[aria-current='true'] {
  background: #eef4ff;
  border-color: #456dea;
  color: #1c50c4;
}
.queue button:hover {
  background: #f5f8ff;
}
small {
  color: #6b7d96;
  font-size: 12px;
  display: block;
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--tone, #b7c4d8);
  flex: none;
  margin-top: 6px;
}
.passed {
  --tone: #078763;
}
.failed {
  --tone: #d24a49;
}
.blocked {
  --tone: #c1760c;
}
.retest {
  --tone: #5857cf;
}
.sheet {
  padding: 22px 26px;
  flex: 1;
  overflow-wrap: anywhere;
}
.meta,
footer {
  justify-content: space-between;
}
h2 {
  font-size: 21px;
  margin: 8px 0 20px;
}
h4,
label {
  font-size: 14px;
  font-weight: 600;
  margin: 16px 0 7px;
}
p,
.steps span {
  white-space: pre-wrap;
  font-size: 14px;
  line-height: 1.6;
}
p {
  margin: 6px 0 14px;
}
.steps,
.inputs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
}
.steps {
  border: 1px solid #dfe7f2;
  border-radius: 8px;
  overflow: hidden;
  gap: 0;
  margin: 16px 0;
}
.steps > * {
  padding: 11px 14px;
  white-space: pre-wrap;
  background: #f7f9fc;
  font-size: 13px;
}
.steps span {
  background: white;
  border-top: 1px solid #edf1f7;
}
.inputs :deep(.el-textarea) {
  margin-top: 8px;
}
.bug {
  background: #f5f8ff;
  padding: 12px;
  margin-bottom: 8px;
  border-radius: 8px;
  font-size: 13px;
}
.bug a {
  color: #2658d5;
  margin-right: auto;
}
.attachments {
  margin: 10px 0;
}
footer {
  position: sticky;
  bottom: 0;
  padding: 16px 22px;
  background: #fff;
  border-top: 1px solid #e5eaf2;
  z-index: 2;
}
footer .el-button {
  margin: 0;
}
.choices button {
  border: 1px solid #dbe3ef;
  border-radius: 7px;
  background: #fff;
  padding: 8px 15px;
  color: var(--tone);
  cursor: pointer;
  font-weight: 600;
}
.choices button[aria-pressed='true'] {
  background: var(--tone);
  border-color: var(--tone);
  color: white;
}
@media (max-width: 850px) {
  .runner {
    height: auto;
  }
  .panes,
  .inputs {
    grid-template-columns: 1fr;
  }
  .queue {
    max-height: 150px;
  }
  .sheet,
  footer {
    padding: 14px;
  }
  main {
    overflow: visible;
  }
}
</style>
