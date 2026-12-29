<template>
  <el-drawer
    :model-value="true"
    :title="t('center.detail')"
    size="min(540px,100vw)"
    append-to-body
    @close="$emit('close')"
  >
    <el-result v-if="failed" icon="warning" :title="t('center.loadError')">
      <template #extra
        ><el-button @click="load">{{ t('center.refresh') }}</el-button></template
      >
    </el-result>
    <el-skeleton v-else-if="!row" animated />
    <article v-else>
      <small
        >{{ t('center.kinds.' + row.kind) }} #{{ row.id }} ·
        {{ dayjs(row.created).format('YYYY-MM-DD HH:mm:ss') }}</small
      >
      <h2>{{ row.title }}</h2>
      <el-tag
        :type="row.status === 'failed' ? 'danger' : row.status === 'completed' ? 'success' : 'info'"
        >{{ t('center.' + row.status) }}</el-tag
      >
      <span v-if="row.total">{{ t('center.counts', row) }}</span>
      <el-progress
        v-if="active(row) && row.progress != null"
        :percentage="Math.min(100, Math.max(0, row.progress))"
      />
      <p v-if="row.reason" class="reason">{{ row.reason }}</p>
      <h3>{{ t('center.log') }}</h3>
      <pre v-if="row.log">{{ row.log }}</pre>
      <p v-else>{{ t(active(row) ? 'center.wait' : 'center.noLog') }}</p>
      <el-image
        v-for="(url, index) in row.images"
        :key="index"
        :src="url"
        fit="cover"
        :initial-index="index"
        :preview-src-list="row.images"
        preview-teleported
      />
      <p v-if="row.kind === 'api' && row.status === 'failed' && row.own && !row.retry">
        {{ t('center.legacy') }}
      </p>
      <p v-if="row.kind === 'app' && row.retry">{{ t('center.package') }}</p>
      <footer>
        <el-button v-if="source" @click="router.push(source)">{{ t('center.original') }}</el-button>
        <el-button
          v-if="row.status === 'failed'"
          @click="router.push({ path: '/defects/create', query: { origin: row.key } })"
        >
          {{ t('center.defect') }}
        </el-button>
        <el-button v-if="row.retry" type="primary" :loading="busy" @click="retry">{{
          t('center.retry')
        }}</el-button>
        <el-button v-if="active(row)" @click="load">{{ t('center.refresh') }}</el-button>
      </footer>
    </article>
  </el-drawer>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useAccess } from '@/stores/access'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import dayjs from 'dayjs'
import api from '@/utils/api'
import { runTestCase } from '@/api/ui_automation'
import { executeTestCase } from '@/api/app-automation'
import { active, kinds, taskDetail, useCenter } from '@/stores/center'

const props = defineProps({ task: { type: String, required: true } })
const emit = defineEmits(['close'])
const { t } = useI18n()
const router = useRouter()
const center = useCenter()
const access = useAccess()
const row = ref(null)
const failed = ref(false)
const busy = ref(false)
const source = computed(() => {
  const item = row.value
  if (item.kind === 'perf')
    return '/performance-testing/executions/' + item.id + (active(item) ? '/monitor' : '')
  if (item.kind === 'ai') return '/ai-generation/task-detail/' + encodeURIComponent(item.task)
  const path = {
    api: '/api-testing/reports',
    ui: '/ui-automation/executions',
    app: '/app-automation/executions',
    suite: '/ui-automation/suites',
    browser: '/ai-intelligent-mode/execution-records',
    analysis: '/ai-generation/requirement-analysis'
  }[item.kind]
  return (
    path && {
      path,
      query: {
        project: item.project,
        focus: ['api', 'ui', 'app'].includes(item.kind) ? item.id : undefined
      }
    }
  )
})

let version = 0
async function load() {
  const token = ++version
  const [kind, id] = props.task.split(':')
  try {
    if (!kinds.includes(kind) || !/^\d+$/.test(id)) throw new Error()
    const { data } = await taskDetail(kind, id)
    if (token === version) {
      row.value = data
      failed.value = false
    }
  } catch {
    if (token === version) {
      row.value = null
      failed.value = true
    }
  }
}
load()
watch(
  () => access.projects.map((p) => [p.module, p.id, ...p.permissions]).join('|'),
  () => {
    center.finish()
    row.value = null
    load()
  }
)
watch(
  () => center.tick,
  () => {
    if (active(row.value) || failed.value) load()
  }
)

async function retry() {
  const {
    kind,
    retry: { id, params }
  } = row.value
  if (!(await center.confirm(kind, id, params))) return
  busy.value = true
  const launch = {
    api: () => api.post('/api-testing/test-suites/' + id + '/execute/', params, { timeout: 600000 }),
    ui: () => runTestCase(id, params),
    app: () => executeTestCase(id, params)
  }
  try {
    const request = launch[kind]()
    emit('close')
    ElMessage.info(t('center.background'))
    const response = await request
    if (response.data.success === false || response.data.status === 'FAILED')
      ElMessage.warning(t('center.failed'))
    else ElMessage.success(t('center.submitted'))
  } catch {
    ElMessage.error(t('center.submitError'))
  } finally {
    busy.value = false
    center.refresh()
  }
}
</script>
<style scoped>
article {
  color: #243755;
  overflow-wrap: anywhere;
}
small,
p {
  color: #657590;
  line-height: 1.6;
}
h2 {
  margin: 10px 0 18px;
  font-size: 21px;
}
h3 {
  font-size: 15px;
  margin: 26px 0 12px;
}
span {
  margin-right: 12px;
}
.reason {
  padding: 14px;
  background: #fff3f4;
  color: #aa3645;
  border-radius: 9px;
  white-space: pre-wrap;
}
pre {
  background: #182842;
  color: #dcecff;
  border-radius: 10px;
  white-space: pre-wrap;
  max-height: 38vh;
  overflow: auto;
  padding: 16px;
  line-height: 1.65;
}
.el-image {
  width: 120px;
  height: 80px;
  margin: 4px;
  border: 1px solid #dee7f0;
  border-radius: 6px;
}
.el-progress {
  margin-top: 16px;
}
footer {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 24px;
}
footer button {
  margin: 0;
}
</style>
