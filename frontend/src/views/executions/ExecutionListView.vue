<template>
  <div class="execution-list">
    <div class="header">
      <h1>{{ $t('execution.testPlan') }}</h1>
      <div class="header-actions">
        <el-button
          v-if="selectedPlans.length > 0"
          type="danger"
          :icon="Delete"
          @click="batchDeletePlans"
          :disabled="isDeleting">
          {{ $t('execution.batchDelete') }} ({{ selectedPlans.length }})
        </el-button>
        <el-button type="primary" @click="openCreatePlanDialog">
          <el-icon><Plus /></el-icon>
          {{ $t('execution.newPlan') }}
        </el-button>
      </div>
    </div>

    <div class="filter-bar">
      <el-form :inline="true">
        <el-form-item :label="$t('execution.project')">
          <el-select v-model="filters.project" filterable :placeholder="$t('execution.selectProject')" clearable style="width: 200px">
            <el-option v-for="item in projects" :key="item.id" :label="item.name" :value="item.id"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item :label="$t('execution.status')">
          <el-select v-model="filters.is_active" :placeholder="$t('execution.selectStatus')" clearable style="width: 120px">
            <el-option :label="$t('execution.filterActive')" :value="true"></el-option>
            <el-option :label="$t('execution.filterClosed')" :value="false"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="applyFilters">{{ $t('common.search') }}</el-button>
          <el-button @click="resetFilters">{{ $t('common.reset') }}</el-button>
        </el-form-item>
      </el-form>
    </div>

    <DataTable ref="grid" name="plans" :columns="columns" :filters="filters" @apply="restoreView" :selection="selectedPlans"
      :data="testPlans"
      style="width: 100%"
      v-loading="loading"
      @selection-change="handleSelectionChange">

          <template #default="{ shown,column }">
          <el-table-column type="selection" reserve-selection width="55" :selectable="row => access.can('projects', row.project_ids)" />
      <el-table-column
        type="index"
        v-if="shown('index')" v-bind="column('index', 80)"

        :index="getSerialNumber" />
      <el-table-column fixed="left" prop="name" :label="$t('execution.planName')" min-width="200">
        <template #default="scope">
          <el-link type="primary" @click="viewPlan(scope.row.id)">
            {{ scope.row.name }}
          </el-link>
        </template>
      </el-table-column>
      <el-table-column prop="projects" v-if="shown('projects')" v-bind="column('projects', 200)">
        <template #default="scope">
          <span v-if="scope.row.projects && scope.row.projects.length > 0">
            {{ scope.row.projects.join(', ') }}
          </span>
          <span v-else>{{ $t('execution.noData') }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="version" v-if="shown('version')" v-bind="column('version', 120)"></el-table-column>
      <el-table-column prop="creator.username" v-if="shown('creator')" v-bind="column('creator', 120)"></el-table-column>
      <el-table-column v-if="shown('status')" v-bind="column('status', 100)">
        <template #default="scope">
          <el-tag :type="scope.row.is_active ? 'success' : 'info'">
            {{ scope.row.is_active ? $t('execution.active') : $t('execution.closed') }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" v-if="shown('created_at')" v-bind="column('created_at', 180)">
        <template #default="scope">
          {{ formatDate(scope.row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column :label="$t('execution.actions')" width="220" fixed="right" class-name="action-col">
        <template #default="scope">
          <el-button size="small" type="primary" @click="viewPlan(scope.row.id)">
            {{ $t('execution.viewExecution') }}
          </el-button>
          <el-button size="small" type="warning" :disabled="!access.can('projects', scope.row.project_ids, 'edit')" @click="editPlan(scope.row)">
            {{ $t('common.edit') }}
          </el-button>
          <el-button
            size="small"
            :type="scope.row.is_active ? 'danger' : 'success'"
            :disabled="!access.can('projects', scope.row.project_ids, 'edit')" @click="togglePlanStatus(scope.row)">
            {{ scope.row.is_active ? $t('execution.closePlan') : $t('execution.activatePlan') }}
          </el-button>
        </template>
      </el-table-column>
    </template>
      </DataTable>

    <div class="pagination">
      <el-pagination v-if="total > 0"
        v-model:current-page="currentPage"
        v-model:page-size="pageSize"
        :page-sizes="[10, 20, 50, 100]"
        :small="false"
        :total="total"
        layout="total, sizes, prev, pager, next, jumper"
        @size-change="handleSizeChange"
        @current-change="handleCurrentChange"
      />
    </div>

    <!-- 创建测试计划对话框 -->
    <el-dialog :title="$t('execution.createPlanDialog')" v-model="isCreatePlanDialogOpen" width="600px" :close-on-click-modal="false">
      <el-form :model="newPlanForm" :rules="planRules" ref="planFormRef" label-width="100px">
        <el-form-item :label="$t('execution.planName')" prop="name">
          <el-input v-model="newPlanForm.name" :placeholder="$t('execution.planNamePlaceholder')"></el-input>
        </el-form-item>
        <el-form-item :label="$t('execution.planDescription')">
          <el-input
            v-model="newPlanForm.description"
            type="textarea"
            :rows="3"
            :placeholder="$t('execution.planDescriptionPlaceholder')">
          </el-input>
        </el-form-item>
        <el-form-item :label="$t('execution.relatedProjects')" prop="projects">
          <el-select
            v-model="newPlanForm.projects"
            multiple
            :placeholder="$t('execution.selectProjects')"
            style="width: 100%">
            <el-option v-for="item in projects" :key="item.id" :label="item.name" :value="item.id"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item :label="$t('execution.relatedVersion')">
          <el-select v-model="newPlanForm.version" clearable :placeholder="$t('execution.selectVersion')" style="width: 100%">
            <el-option v-for="item in versions" :key="item.id" :label="item.name" :value="item.id"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item :label="$t('execution.testCases')" prop="testcases">
          <div class="testcase-picker-trigger">
            <el-button
              type="primary"
              plain
              :disabled="!newPlanForm.projects || newPlanForm.projects.length === 0"
              @click="openTestcaseSelector('create')"
            >
              {{ $t('execution.selectTestcasesButton') }}
            </el-button>
            <span class="testcase-selection-tip">
              {{
                newPlanForm.testcases.length > 0
                  ? $t('execution.selectedTestcasesCount', { count: newPlanForm.testcases.length })
                  : $t('execution.noTestcasesSelected')
              }}
            </span>
            <el-button
              v-if="newPlanForm.testcases.length > 0"
              link
              type="primary"
              @click="openTestcaseSelector('create')"
            >
              {{ $t('execution.modifyTestcasesSelection') }}
            </el-button>
          </div>
        </el-form-item>
        <el-form-item :label="$t('execution.assignees')">
          <el-select v-model="newPlanForm.assignees" multiple :placeholder="$t('execution.selectAssignees')" style="width: 100%">
            <el-option v-for="item in users" :key="item.id" :label="item.username" :value="item.id"></el-option>
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <span class="dialog-footer">
          <el-button @click="isCreatePlanDialogOpen = false">{{ $t('common.cancel') }}</el-button>
          <el-button type="primary" @click="createPlan" :loading="creating">{{ $t('execution.createPlan') }}</el-button>
        </span>
      </template>
    </el-dialog>

    <!-- 编辑测试计划对话框 -->
    <el-dialog :title="$t('execution.editPlanDialog')" v-model="isEditPlanDialogOpen" width="600px" :close-on-click-modal="false">
      <el-form :model="editPlanForm" :rules="planRules" ref="editPlanFormRef" label-width="100px">
        <el-form-item :label="$t('execution.planName')" prop="name">
          <el-input v-model="editPlanForm.name" :placeholder="$t('execution.planNamePlaceholder')"></el-input>
        </el-form-item>
        <el-form-item :label="$t('execution.planDescription')">
          <el-input
            v-model="editPlanForm.description"
            type="textarea"
            :rows="3"
            :placeholder="$t('execution.planDescriptionPlaceholder')">
          </el-input>
        </el-form-item>
        <el-form-item :label="$t('execution.relatedProjects')" prop="projects">
          <el-select v-model="editPlanForm.projects" multiple :placeholder="$t('execution.selectProjects')" style="width: 100%">
            <el-option v-for="item in projects" :key="item.id" :label="item.name" :value="item.id"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item :label="$t('execution.relatedVersion')">
          <el-select v-model="editPlanForm.version" clearable :placeholder="$t('execution.selectVersion')" style="width: 100%">
            <el-option v-for="item in versions" :key="item.id" :label="item.name" :value="item.id"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item :label="$t('execution.testCases')" prop="testcases">
          <div class="testcase-picker-trigger">
            <el-button
              type="primary"
              plain
              :disabled="!editPlanForm.projects || editPlanForm.projects.length === 0"
              @click="openTestcaseSelector('edit')"
            >
              {{ $t('execution.selectTestcasesButton') }}
            </el-button>
            <span class="testcase-selection-tip">
              {{
                editPlanForm.testcases.length > 0
                  ? $t('execution.selectedTestcasesCount', { count: editPlanForm.testcases.length })
                  : $t('execution.noTestcasesSelected')
              }}
            </span>
            <el-button
              v-if="editPlanForm.testcases.length > 0"
              link
              type="primary"
              @click="openTestcaseSelector('edit')"
            >
              {{ $t('execution.modifyTestcasesSelection') }}
            </el-button>
          </div>
        </el-form-item>
        <el-form-item :label="$t('execution.assignees')">
          <el-select v-model="editPlanForm.assignees" multiple :placeholder="$t('execution.selectAssignees')" style="width: 100%">
            <el-option v-for="item in users" :key="item.id" :label="item.username" :value="item.id"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item :label="$t('execution.planStatus')">
          <el-switch
            v-model="editPlanForm.is_active"
            :active-text="$t('execution.activeText')"
            :inactive-text="$t('execution.inactiveText')">
          </el-switch>
        </el-form-item>
      </el-form>
      <template #footer>
        <span class="dialog-footer">
          <el-button @click="isEditPlanDialogOpen = false">{{ $t('common.cancel') }}</el-button>
          <el-button type="primary" @click="updatePlan" :loading="updating">{{ $t('execution.updatePlan') }}</el-button>
        </span>
      </template>
    </el-dialog>

    <el-dialog
      v-model="testcaseSelectorVisible"
      :title="$t('execution.testcaseSelectorTitle')"
      width="1100px"
      :close-on-click-modal="false"
    >
      <div class="testcase-selector-container">
        <div class="testcase-search-bar">
          <el-form :inline="true">
            <el-form-item :label="$t('execution.testcaseKeyword')">
              <el-input
                v-model="testcaseSelectorFilters.keyword"
                :placeholder="$t('execution.testcaseKeywordPlaceholder')"
                clearable
                style="width: 220px"
              />
            </el-form-item>
            <el-form-item :label="$t('execution.testcasePriority')">
              <el-select v-model="testcaseSelectorFilters.priority" clearable style="width: 160px">
                <el-option :label="$t('execution.allPriorities')" value="" />
                <el-option :label="$t('testcase.low')" value="low" />
                <el-option :label="$t('testcase.medium')" value="medium" />
                <el-option :label="$t('testcase.high')" value="high" />
                <el-option :label="$t('testcase.critical')" value="critical" />
              </el-select>
            </el-form-item>
            <el-form-item :label="$t('execution.testcaseType')">
              <el-select v-model="testcaseSelectorFilters.test_type" clearable style="width: 180px">
                <el-option :label="$t('execution.allTypes')" value="" />
                <el-option :label="$t('testcase.functional')" value="functional" />
                <el-option :label="$t('testcase.integration')" value="integration" />
                <el-option :label="$t('testcase.api')" value="api" />
                <el-option :label="$t('testcase.ui')" value="ui" />
                <el-option :label="$t('testcase.performance')" value="performance" />
                <el-option :label="$t('testcase.security')" value="security" />
              </el-select>
            </el-form-item>
            <el-form-item>
              <el-button type="primary">{{ $t('common.search') }}</el-button>
              <el-button @click="resetTestcaseSelectorFilters">{{ $t('execution.resetSearch') }}</el-button>
            </el-form-item>
          </el-form>
        </div>

        <el-table
          ref="testcaseSelectorTableRef"
          :data="testcaseSelectorList"
          v-loading="loadingTestcases"
          @selection-change="handleTestcaseSelectorSelectionChange"
          row-key="id"
          max-height="420"
        >
          <el-table-column type="selection" width="55" :reserve-selection="true" />
          <el-table-column :label="$t('execution.testcaseCode')" width="90">
            <template #default="{ row }">
              {{ row.id }}
            </template>
          </el-table-column>
          <el-table-column prop="title" :label="$t('execution.testcaseTitle')" min-width="420" show-overflow-tooltip />
          <el-table-column prop="priority" :label="$t('execution.testcasePriority')" width="120">
            <template #default="{ row }">
              <el-tag :class="`priority-tag ${row.priority}`">{{ getTestcasePriorityText(row.priority) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="test_type" :label="$t('execution.testcaseType')" width="140">
            <template #default="{ row }">
              {{ getTestcaseTypeText(row.test_type) }}
            </template>
          </el-table-column>
          <el-table-column prop="project__name" :label="$t('execution.testcaseProject')" width="180" show-overflow-tooltip />
        </el-table>
      </div>
      <template #footer>
        <span class="dialog-footer">
          <el-button @click="testcaseSelectorVisible = false">{{ $t('common.cancel') }}</el-button>
          <el-button type="primary" @click="confirmTestcaseSelection">
            {{ $t('execution.confirmSelectTestcases', { count: testcaseTempSelectedIds.length }) }}
          </el-button>
        </span>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import DataTable from '@/components/common/DataTable.vue'
import { computed as tableComputed } from 'vue'

import { useProjectPicker } from '@/composables/useProjectPicker'
import { toRef as projectRef } from 'vue'
import { useListState } from '@/composables/useListState'
import { useAccess } from '@/stores/access'
const access = useAccess()
import { ref, reactive, onMounted, watch, computed, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Delete } from '@element-plus/icons-vue'
import api from '@/utils/api'

const { t } = useI18n()

const router = useRouter()
const loading = ref(false)
const creating = ref(false)
const updating = ref(false)
const testPlans = ref([])
const projects = ref([])
const versions = ref([])
const filteredTestcases = ref([])
const loadingTestcases = ref(false)
const users = ref([])
const selectedPlans = ref([])
const isDeleting = ref(false)
const testcaseSelectorVisible = ref(false)
const testcaseSelectorMode = ref('create')
const testcaseSelectorTableRef = ref()
const testcaseTempSelectedIds = ref([])
const isSyncingTestcaseSelectorSelection = ref(false)
const testcaseSelectorFilters = reactive({
  keyword: '',
  priority: '',
  test_type: ''
})

// 分页
const total = ref(0)

// 筛选
const { currentPage, pageSize, filters, syncQuery, retryFirstPage } = useListState({
  project: null,
  is_active: null
}, [10, 20, 50, 100], 20)

// 表单
const isCreatePlanDialogOpen = ref(false)
const isEditPlanDialogOpen = ref(false)
const planFormRef = ref()
const editPlanFormRef = ref()
const currentEditingPlan = ref(null)
const newPlanForm = reactive({
  name: '',
  description: '',
  projects: [], // 改为数组
  version: null,
  testcases: [],
  assignees: []
})

const editPlanForm = reactive({
  id: null,
  name: '',
  description: '',
  projects: [],
  version: null,
  testcases: [],
  assignees: [],
  is_active: true
})

const planRules = {
  name: [
    { required: true, message: computed(() => t('execution.planNameRequired')), trigger: 'blur' }
  ],
  projects: [
    { required: true, message: computed(() => t('execution.projectsRequired')), trigger: 'change' }
  ],
  testcases: [
    { type: 'array', required: true, min: 1, message: computed(() => t('execution.testcasesRequired')), trigger: 'change' }
  ]
}

let listVersion = 0
const fetchTestPlans = async () => {
  const request = ++listVersion
  syncQuery()
  loading.value = true
  try {
    const params = {
      page: currentPage.value,
      page_size: pageSize.value,
      ...filters
    }
    // 过滤掉空值
    Object.keys(params).forEach(key => {
      if (params[key] === null || params[key] === '') {
        delete params[key]
      }
    })

    const response = await api.get('/executions/plans/', { params })
    if (request !== listVersion) return
    testPlans.value = response.data.results || response.data || []
    total.value = response.data.count || testPlans.value.length
  } catch (error) {
    if (request !== listVersion) return
    if (retryFirstPage(error)) return fetchTestPlans()
    testPlans.value = []
    total.value = 0
    ElMessage.error(t('execution.fetchListFailed'))
  } finally {
    if (request === listVersion) loading.value = false
  }
}

const fetchBasicData = async () => {
  try {
    const [projectsRes, usersRes] = await Promise.all([
      api.get('/projects/list/'), // 只显示用户参与的项目
      api.get('/users/users/') // 修正用户API路径
    ])
    
    projects.value = (projectsRes.data.results || projectsRes.data || []).filter(item => item !== null && item !== undefined)
    users.value = (usersRes.data.results || usersRes.data || []).filter(item => item !== null && item !== undefined)
  } catch (error) {
    console.error('获取基础数据失败:', error)
  }
}

// Only a response for the latest project selection can populate the dialog.
let optionsVersion = 0
const loadTestcasesByProjects = async (projectIds) => {
  const request = ++optionsVersion
  filteredTestcases.value = []
  versions.value = []
  loadingTestcases.value = !!projectIds.length
  if (!projectIds.length) return
  try {
    const params = new URLSearchParams()
    projectIds.forEach(id => params.append('project_ids', id))
    const [cases, releases] = await Promise.all([
      api.get(`/executions/plans/testcases_by_projects/?${params}`),
      api.get(`/versions/projects/${projectIds[0]}/versions/`)
    ])
    if (request !== optionsVersion) return
    filteredTestcases.value = cases.data.results || []
    versions.value = releases.data.filter(version =>
      projectIds.every(id => version.projects.some(project => project.id === id)))
    return true
  } catch (error) {
    if (request === optionsVersion) ElMessage.error(t('execution.fetchTestcasesFailed'))
  } finally {
    if (request === optionsVersion) loadingTestcases.value = false
  }
}

const testcaseSelectorList = computed(() => {
  return filteredTestcases.value.filter(item => {
    const keyword = testcaseSelectorFilters.keyword.trim().toLowerCase()
    const matchKeyword = !keyword || item.title?.toLowerCase().includes(keyword)
    const matchPriority = !testcaseSelectorFilters.priority || item.priority === testcaseSelectorFilters.priority
    const matchType = !testcaseSelectorFilters.test_type || item.test_type === testcaseSelectorFilters.test_type
    return matchKeyword && matchPriority && matchType
  })
})

const getCurrentPlanForm = () => (
  testcaseSelectorMode.value === 'edit' ? editPlanForm : newPlanForm
)

const syncDialogTableSelection = async () => {
  await nextTick()
  if (!testcaseSelectorTableRef.value) return
  isSyncingTestcaseSelectorSelection.value = true
  try {
    testcaseSelectorTableRef.value.clearSelection()
    testcaseSelectorList.value.forEach(item => {
      if (testcaseTempSelectedIds.value.includes(item.id)) {
        testcaseSelectorTableRef.value.toggleRowSelection(item, true)
      }
    })
    await nextTick()
  } finally {
    isSyncingTestcaseSelectorSelection.value = false
  }
}

const openTestcaseSelector = async (mode) => {
  testcaseSelectorMode.value = mode
  const currentForm = getCurrentPlanForm()
  if (!currentForm.projects || currentForm.projects.length === 0) {
    ElMessage.warning(t('execution.selectProjectBeforeOpenTestcases'))
    return
  }

  if (!filteredTestcases.value.length) {
    await loadTestcasesByProjects(currentForm.projects)
  }

  testcaseTempSelectedIds.value = [...currentForm.testcases]
  testcaseSelectorVisible.value = true
  await syncDialogTableSelection()
}

const handleTestcaseSelectorSelectionChange = (selection) => {
  if (isSyncingTestcaseSelectorSelection.value) {
    return
  }
  const visibleIds = testcaseSelectorList.value.map(item => item.id)
  const hiddenSelectedIds = testcaseTempSelectedIds.value.filter(id => !visibleIds.includes(id))
  testcaseTempSelectedIds.value = [
    ...hiddenSelectedIds,
    ...selection.map(item => item.id)
  ]
}

const confirmTestcaseSelection = () => {
  const currentForm = getCurrentPlanForm()
  currentForm.testcases = [...testcaseTempSelectedIds.value]
  testcaseSelectorVisible.value = false
}

const resetTestcaseSelectorFilters = async () => {
  testcaseSelectorFilters.keyword = ''
  testcaseSelectorFilters.priority = ''
  testcaseSelectorFilters.test_type = ''
  await syncDialogTableSelection()
}

const getTestcasePriorityText = (priority) => {
  const textMap = {
    low: t('testcase.low'),
    medium: t('testcase.medium'),
    high: t('testcase.high'),
    critical: t('testcase.critical')
  }
  return textMap[priority] || priority
}

const getTestcaseTypeText = (type) => {
  const textMap = {
    functional: t('testcase.functional'),
    integration: t('testcase.integration'),
    api: t('testcase.api'),
    ui: t('testcase.ui'),
    performance: t('testcase.performance'),
    security: t('testcase.security')
  }
  return textMap[type] || type
}

const createPlan = async () => {
  try {
    await planFormRef.value.validate()
    creating.value = true

    await api.post('/executions/plans/', newPlanForm)
    ElMessage.success(t('execution.createSuccess'))
    isCreatePlanDialogOpen.value = false
    resetPlanForm()
    fetchTestPlans()
  } catch (error) {
    if (error.name !== 'ValidateError') {
      ElMessage.error(t('execution.createFailed'))
    }
  } finally {
    creating.value = false
  }
}

const viewPlan = (id) => {
  router.push({ path: `/ai-generation/executions/${id}`, query: router.currentRoute.value.query })
}

const editPlan = async (plan) => {
  try {
    // 获取完整的测试计划详情
    const response = await api.get(`/executions/plans/${plan.id}/`)
    const planDetail = response.data

    // 设置当前编辑的计划
    currentEditingPlan.value = planDetail

    // 填充编辑表单数据
    Object.assign(editPlanForm, {
      id: planDetail.id,
      name: planDetail.name,
      description: planDetail.description || '',
      projects: planDetail.project_ids || [],
      version: planDetail.version_id ?? null,
      testcases: planDetail.testcases?.map(tc => tc.id) || [],
      assignees: planDetail.assignees || [],
      is_active: planDetail.is_active
    })

    await nextTick()
    isEditPlanDialogOpen.value = true
    loadTestcasesByProjects(editPlanForm.projects)
  } catch (error) {
    ElMessage.error(t('execution.fetchDetailFailed'))
  }
}

const updatePlan = async () => {
  try {
    if (updating.value) return
    updating.value = true
    await editPlanFormRef.value.validate()
    const kept = new Set(editPlanForm.testcases)
    const removed = currentEditingPlan.value.testcases.filter(tc => !kept.has(tc.id))
    if (removed.length && !await ElMessageBox.confirm(
      t('flow.removeFromPlan', { count: removed.length }), t('common.warning'), { type: 'warning' }
    ).catch(() => false)) return

    const updateData = {
      revision: currentEditingPlan.value.updated_at,
      name: editPlanForm.name,
      description: editPlanForm.description,
      projects: editPlanForm.projects,
      version: editPlanForm.version,
      testcases: editPlanForm.testcases,
      assignees: editPlanForm.assignees,
      is_active: editPlanForm.is_active
    }

    await api.put(`/executions/plans/${editPlanForm.id}/`, updateData)
    ElMessage.success(t('execution.updateSuccess'))
    isEditPlanDialogOpen.value = false
    resetEditForm()
    fetchTestPlans()
  } catch (error) {
    if (error.name !== 'ValidateError') {
      ElMessage.error(error.response?.data?.detail || t('execution.updateFailed'))
    }
  } finally {
    updating.value = false
  }
}

const resetEditForm = () => {
  Object.assign(editPlanForm, {
    id: null,
    name: '',
    description: '',
    projects: [],
    version: null,
    testcases: [],
    assignees: [],
    is_active: true
  })
  currentEditingPlan.value = null
  editPlanFormRef.value?.resetFields()
}

const togglePlanStatus = async (plan) => {
  try {
    const action = plan.is_active ? t('execution.closePlan') : t('execution.activatePlan')
    await ElMessageBox.confirm(t('execution.toggleStatusConfirm', { action }), t('common.confirm'), {
      type: 'warning'
    })

    await api.patch(`/executions/plans/${plan.id}/`, {
      revision: plan.updated_at,
      is_active: !plan.is_active
    })

    ElMessage.success(t('execution.toggleStatusSuccess', { action }))
    fetchTestPlans()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error(t('execution.toggleStatusFailed'))
    }
  }
}

const openCreatePlanDialog = () => {
  resetPlanForm()
  isCreatePlanDialogOpen.value = true
}

const resetPlanForm = () => {
  Object.assign(newPlanForm, {
    name: '',
    description: '',
    projects: [], // 改为数组
    version: null,
    testcases: [],
    assignees: []
  })
  filteredTestcases.value = [] // 清空过滤后的测试用例
  loadingTestcases.value = false // 重置加载状态
  planFormRef.value?.resetFields()
}

const applyFilters = () => {
  currentPage.value = 1
  fetchTestPlans()
}

const resetFilters = () => {
  Object.assign(filters, {
    project: null,
    is_active: null
  })
  currentPage.value = 1
  fetchTestPlans()
}

const handleSizeChange = (val) => {
  pageSize.value = val
  currentPage.value = 1
  fetchTestPlans()
}

const handleCurrentChange = (val) => {
  currentPage.value = val
  fetchTestPlans()
}

const formatDate = (dateString) => {
  if (!dateString) return '-'
  return new Date(dateString).toLocaleString()
}

// 处理选择变化
const handleSelectionChange = (selection) => {
  selectedPlans.value = selection
}

// 获取序号
const getSerialNumber = (index) => {
  return (currentPage.value - 1) * pageSize.value + index + 1
}

// 批量删除
const batchDeletePlans = async () => {
  const plans = [...selectedPlans.value]
  if (selectedPlans.value.length === 0) {
    ElMessage.warning(t('execution.selectFirst'))
    return
  }

  try {
    await ElMessageBox.confirm(
      t('execution.batchDeleteConfirm', { count: plans.length }),
      t('common.warning'),
      {
        confirmButtonText: t('common.confirm'),
        cancelButtonText: t('common.cancel'),
        type: 'warning'
      }
    )

    isDeleting.value = true
    let successCount = 0
    let failCount = 0

    for (const plan of plans) {
      try {
        await api.delete(`/executions/plans/${plan.id}/`)
        successCount++
      } catch (error) {
        console.error(`删除测试计划 ${plan.id} 失败:`, error)
        failCount++
      }
    }

    if (successCount > 0) {
      if (failCount > 0) {
        ElMessage.success(t('execution.batchDeletePartialSuccess', { successCount, failCount }))
      } else {
        ElMessage.success(t('execution.batchDeleteSuccess', { successCount }))
      }
    } else {
      ElMessage.error(t('execution.batchDeleteFailed'))
    }

    grid.value?.clear()
    selectedPlans.value = []
    fetchTestPlans()

  } catch (error) {
    if (error !== 'cancel') {
      console.error('批量删除失败:', error)
      ElMessage.error(t('execution.batchDeleteFailed'))
    }
  } finally {
    isDeleting.value = false
  }
}

for (const [form, opened] of [[newPlanForm, isCreatePlanDialogOpen], [editPlanForm, isEditPlanDialogOpen]]) {
  watch(() => [...form.projects], async ids => {
    if (!opened.value) return
    // Retain existing cases when adding a project; removing a project only removes its own cases.
    const known = [...(currentEditingPlan.value?.testcases || []), ...filteredTestcases.value]
    const removed = new Set(known.filter(tc => !ids.includes(tc.project_id)).map(tc => tc.id))
    form.testcases = form.testcases.filter(id => !removed.has(id))
    const loaded = await loadTestcasesByProjects(ids)
    if (loaded && !versions.value.some(v => v.id === form.version)) {
      form.version = null
    }
  })
}

watch(testcaseSelectorList, () => {
  if (testcaseSelectorVisible.value) {
    syncDialogTableSelection()
  }
})

onMounted(() => {
  fetchTestPlans()
  fetchBasicData()
})

useProjectPicker('projects', projectRef(filters, 'project'), projects, applyFilters)
const grid=ref()
const columns=tableComputed(()=>({
  index: t('execution.serialNumber'),
  projects: t('execution.projects'),
  version: t('execution.version'),
  creator: t('execution.creator'),
  status: t('execution.status'),
  created_at: t('execution.createdAt')
}))
function restoreView(values){
  Object.assign(filters, values)
  applyFilters()
}
</script>

<style scoped>
.execution-list {
  padding: 20px;
}

.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.header-actions {
  display: flex;
  gap: 10px;
}

.filter-bar {
  margin-bottom: 20px;
  padding: 16px;
  background: #f8f9fa;
  border-radius: 4px;
}

.pagination {
  margin-top: 20px;
  display: flex;
  justify-content: center;
}

.testcase-picker-trigger {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}

.testcase-selection-tip {
  color: #606266;
  font-size: 14px;
}

.testcase-selector-container {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.testcase-search-bar {
  padding: 16px;
  background: #f8f9fa;
  border-radius: 6px;
}

.priority-tag.low {
  color: #67c23a;
}

.priority-tag.medium {
  color: #e6a23c;
}

.priority-tag.high,
.priority-tag.critical {
  color: #f56c6c;
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

/* 操作列：固定右列，按钮强制单行不换行（列宽已留足空间） */
:deep(.action-col .cell) {
  white-space: nowrap;
}
</style>
