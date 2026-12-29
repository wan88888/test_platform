<template>
  <div class="page-container">
    <div class="page-header">
      <h1 class="page-title">缺陷列表</h1>
      <div class="header-actions">
        <el-button @click="exportList">
          <el-icon><Download /></el-icon>
          导出
        </el-button>
        <el-button type="primary" @click="router.push({ path: '/defects/create', query: $route.query })">
          <el-icon><Plus /></el-icon>
          新建缺陷
        </el-button>
      </div>
    </div>

    <div class="card-container">
      <div class="filter-bar">
        <el-row :gutter="12">
          <el-col :xs="24" :sm="12" :md="6">
            <el-input v-model="filters.search" placeholder="搜索标题、编号、描述" clearable @input="searchLater" @keyup.enter="handleSearch">
              <template #prefix>
                <el-icon><Search /></el-icon>
              </template>
            </el-input>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-select v-model="filters.status" placeholder="状态" clearable>
              <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-select v-model="filters.severity" placeholder="严重级别" clearable>
              <el-option v-for="item in severityOptions" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-select v-model="filters.priority" placeholder="优先级" clearable>
              <el-option v-for="item in priorityOptions" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-input v-model="filters.module" placeholder="所属模块" clearable />
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-select v-model="filters.project" placeholder="项目" filterable clearable @change="handleProjectFilterChange">
              <el-option v-for="project in projects" :key="project.id" :label="project.name" :value="project.id" />
            </el-select>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-select
              v-model="filters.version"
              placeholder="版本"
              filterable
              clearable
              :disabled="!filters.project"
            >
              <el-option v-for="version in versions" :key="version.id" :label="version.name" :value="version.id" />
            </el-select>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-select v-model="filters.assignee" placeholder="处理人" filterable clearable>
              <el-option v-for="user in users" :key="user.id" :label="user.username || user.name" :value="user.id" />
            </el-select>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-button type="primary" class="full-width" @click="handleSearch">查询</el-button>
          </el-col>
        </el-row>
      </div>

      <div v-if="selectedRows.length" class="batch-bar">
        <span>已选择 {{ selectedRows.length }} 条</span>
        <el-select v-model="batchAction" placeholder="批量动作" size="small" class="batch-select">
          <el-option label="批量指派" value="assign" />
          <el-option label="设置优先级" value="set_priority" />
          <el-option label="设置版本" value="set_version" />
          <el-option label="批量关闭" value="close" />
          <el-option label="重新打开" value="reopen" />
        </el-select>
        <el-select
          v-if="batchAction === 'assign'"
          v-model="batchPayload.assignee_id"
          size="small"
          filterable
          clearable
          placeholder="处理人"
          class="batch-input"
        >
          <el-option v-for="user in users" :key="user.id" :label="user.username || user.name" :value="user.id" />
        </el-select>
        <el-select
          v-if="batchAction === 'set_priority'"
          v-model="batchPayload.priority"
          size="small"
          placeholder="优先级"
          class="batch-input"
        >
          <el-option v-for="item in priorityOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-select
          v-if="batchAction === 'set_version'"
          v-model="batchPayload.version_id"
          size="small"
          filterable
          clearable
          placeholder="版本"
          class="batch-input"
          :disabled="!filters.project"
        >
          <el-option v-for="version in versions" :key="version.id" :label="version.name" :value="version.id" />
        </el-select>
        <el-button size="small" type="primary" @click="submitBatchAction">执行</el-button>
      </div>

      <DataTable ref="grid" name="defects" :columns="columns" :filters="filters" @apply="restoreView" :selection="selectedRows"
        :data="defects"
        v-loading="loading"
        style="width: 100%"
        @selection-change="selectedRows = $event"
      >
        <template #presets>
          <el-button v-for="key in ['allBugs','mine','verifyMine','critical','week']" :key="key" text
            :type="(filters.scope || 'allBugs')===key?'primary':'default'" @click="preset(key)">{{ t('flow.'+key) }}</el-button>
        </template>
          <template #default="{ shown,column }">
          <el-table-column type="selection" reserve-selection :selectable="row => access.can('projects',row.project)" width="48" />
        <el-table-column fixed="left" prop="code" label="编号" width="150">
          <template #default="{ row }">
            <el-link type="primary" @click="router.push({ path: `/defects/${row.id}`, query: $route.query })">{{ row.code || `#${row.id}` }}</el-link>
          </template>
        </el-table-column>
        <el-table-column prop="title" label="标题" min-width="260" show-overflow-tooltip />
        <el-table-column prop="severity" v-if="shown('severity')" v-bind="column('severity', 110)">
          <template #default="{ row }">
            <el-tag :type="getOptionType(severityOptions, row.severity)">{{ getOptionLabel(severityOptions, row.severity) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="priority" v-if="shown('priority')" v-bind="column('priority', 90)">
          <template #default="{ row }">
            <el-tag :type="getOptionType(priorityOptions, row.priority)">{{ getOptionLabel(priorityOptions, row.priority) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" v-if="shown('status')" v-bind="column('status', 110)">
          <template #default="{ row }">
            <el-tag :type="getOptionType(statusOptions, row.status)">{{ getOptionLabel(statusOptions, row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="module" v-if="shown('module')" v-bind="column('module', 130)" show-overflow-tooltip />
        <el-table-column v-if="shown('assignee')" v-bind="column('assignee', 120)">
          <template #default="{ row }">{{ getUserName(row.assignee) }}</template>
        </el-table-column>
        <el-table-column prop="created_at" v-if="shown('created_at')" v-bind="column('created_at', 170)">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="196" fixed="right">
          <template #default="{ row }">
            <RecordPreview kind="defect" :id="row.id" :title="row.title" />
              <el-button size="small" @click="router.push({ path: `/defects/${row.id}`, query: $route.query })">详情</el-button>
            <el-button size="small" type="primary" @click="router.push({ path: `/defects/${row.id}/edit`, query: $route.query })">编辑</el-button>
          </template>
        </el-table-column>
      </template>
      </DataTable>

      <div class="pagination-container">
        <el-pagination v-if="total > 0"
          v-model:current-page="currentPage"
          :page-size="pageSize"
          :total="total"
          layout="total, prev, pager, next"
          @current-change="fetchDefects"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import DataTable from '@/components/common/DataTable.vue'
import { computed as tableComputed } from 'vue'
import RecordPreview from '@/components/common/RecordPreview.vue'
import { useAccess } from '@/stores/access'
import {useI18n} from 'vue-i18n'
const {t}=useI18n()
const access=useAccess()

import { useProjectPicker } from '@/composables/useProjectPicker'
import { toRef as projectRef } from 'vue'
import { useListState } from '@/composables/useListState'
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Download, Plus, Search } from '@element-plus/icons-vue'
import {debounce} from 'lodash-es'
import dayjs from 'dayjs'
import api from '@/utils/api'
import { bulkActionDefects, exportDefects, getDefects } from '@/api/defects'
import {
  getOptionLabel,
  getOptionType,
  priorityOptions,
  severityOptions,
  statusOptions
} from './options'

const router = useRouter()
const loading = ref(false)
const defects = ref([])
const projects = ref([])
const versions = ref([])
const users = ref([])
const selectedRows = ref([])
const total = ref(0)
const batchAction = ref('')
const batchPayload = reactive({
  assignee_id: '',
  priority: '',
  version_id: ''
})

const { currentPage, pageSize, filters, syncQuery, retryFirstPage } = useListState({
  scope: '',
  search: '',
  status: '',
  severity: '',
  priority: '',
  module: '',
  project: '',
  version: '',
  assignee: ''
}, [20])

const buildParams = () => ({
  page: currentPage.value,
  page_size: pageSize.value,
  scope: filters.scope || undefined,
  search: filters.search || undefined,
  status: filters.status || undefined,
  severity: filters.severity || undefined,
  priority: filters.priority || undefined,
  module: filters.module || undefined,
  project: filters.project || undefined,
  version: filters.version || undefined,
  assignee: filters.assignee || undefined,
  ordering: '-created_at'
})

const normalizeList = (data) => data?.results || data || []

const fetchProjects = async () => {
  try {
    const response = await api.get('/projects/list/')
    projects.value = normalizeList(response.data)
  } catch (error) {
    projects.value = []
  }
}

let versionRequest = 0
const fetchVersions = async (projectId = filters.project) => {
  const request = ++versionRequest
  versions.value = []
  if (!projectId) {
    return
  }

  try {
    const response = await api.get(`/versions/projects/${projectId}/versions/`)
    if (request !== versionRequest) return
    versions.value = normalizeList(response.data)
  } catch (error) {
    if (request !== versionRequest) return
    versions.value = []
  }
}

const fetchUsers = async () => {
  try {
    const response = await api.get('/users/')
    users.value = normalizeList(response.data)
  } catch (error) {
    users.value = []
  }
}

let latestRequest = 0
const fetchDefects = async () => {
  const request = ++latestRequest
  syncQuery()
  loading.value = true
  try {
    const response = await getDefects(buildParams())
    if (request !== latestRequest) return
    const data = response.data || {}
    defects.value = data.results || data || []
    total.value = data.count || defects.value.length
  } catch (error) {
    if (request !== latestRequest) return
    if (retryFirstPage(error)) return fetchDefects()
    defects.value = []
    total.value = 0
    ElMessage.warning('缺陷列表接口暂不可用，已显示空列表')
  } finally {
    if (request === latestRequest) loading.value = false
  }
}

const searchLater = debounce(() => handleSearch(), 300)
onBeforeUnmount(searchLater.cancel)
const handleSearch = () => {
  searchLater.cancel()
  currentPage.value = 1
  fetchDefects()
}

const handleProjectFilterChange = async () => {
  filters.version = ''
  batchPayload.version_id = ''
  await fetchVersions()
}

const getUserName = (user) => {
  if (!user) return '-'
  if (typeof user === 'string') return user
  return user.username || user.name || user.id || '-'
}

const formatDate = (value) => {
  return value ? dayjs(value).format('YYYY-MM-DD HH:mm') : '-'
}

const submitBatchAction = async () => {
  if (!batchAction.value) {
    ElMessage.warning('请选择批量动作')
    return
  }

  const data = {
    action: batchAction.value,
    defect_ids: selectedRows.value.map((row) => row.id)
  }

  if (batchAction.value === 'assign') {
    if (!batchPayload.assignee_id) {
      ElMessage.warning('请选择处理人')
      return
    }
    data.assignee_id = batchPayload.assignee_id
  }

  if (batchAction.value === 'set_priority') {
    if (!batchPayload.priority) {
      ElMessage.warning('请选择优先级')
      return
    }
    data.priority = batchPayload.priority
  }

  if (batchAction.value === 'set_version') {
    if (!filters.project) {
      ElMessage.warning('请先选择项目，再设置版本')
      return
    }
    if (!batchPayload.version_id) {
      ElMessage.warning('请选择版本')
      return
    }
    data.version_id = batchPayload.version_id
  }

  try {
    if (!await ElMessageBox.confirm(t('flow.confirm',{count:data.defect_ids.length}), '批量操作').catch(()=>false)) return
    const response = await bulkActionDefects(data)
    const failures = response.data.results.filter(item=>!item.success)
    ElMessage.success(t('flow.done',{count:response.data.results.length-failures.length}))
    if (failures.length) ElMessage.warning(failures.map(item=>'#'+item.id+' '+item.error).join(' · '))
    grid.value?.clear()
    selectedRows.value = []
    fetchDefects()
  } catch (error) {
    ElMessage.error('批量操作失败')
  }
}

const exportList = async () => {
  try {
    const response = await exportDefects(buildParams())
    const url = window.URL.createObjectURL(new Blob([response.data]))
    const link = document.createElement('a')
    link.href = url
    link.download = `defects-${dayjs().format('YYYYMMDDHHmmss')}.xlsx`
    link.click()
    window.URL.revokeObjectURL(url)
  } catch (error) {
    ElMessage.error('导出失败')
  }
}

onMounted(() => {
  fetchProjects()
  fetchUsers()
  fetchVersions()
  fetchDefects()
})

useProjectPicker('projects', projectRef(filters, 'project'), projects, () => { handleProjectFilterChange(); handleSearch() })
const grid=ref()
const columns=tableComputed(()=>({
  severity: '严重级别',
  priority: '优先级',
  status: '状态',
  module: '模块',
  assignee: '处理人',
  created_at: '创建时间'
}))
function restoreView(values){
  Object.assign(filters, values)
  fetchVersions()
  handleSearch()
}
function preset(key){
  const empty = Object.fromEntries(Object.keys(filters).map(k=>[k,'']))
  restoreView({...empty, project:filters.project, scope:key==='allBugs'?'':key})
}
</script>

<style lang="scss" scoped>
.header-actions,
.batch-bar {
  display: flex;
  align-items: center;
  gap: 10px;
}

.filter-bar {
  margin-bottom: 16px;

  // 筛选项在窄屏下会折成多行，el-row 的 gutter 只产生水平间距，
  // 折行后行与行之间没有纵向间距会“挤到一起”，这里补一个 row-gap
  :deep(.el-row) {
    row-gap: 12px;
  }
}

.full-width {
  width: 100%;
}

.batch-bar {
  margin-bottom: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #f5f7fa;
}

.batch-select {
  width: 140px;
}

.batch-input {
  width: 160px;
}

.pagination-container {
  display: flex;
  justify-content: center;
  margin-top: 20px;
}
</style>
