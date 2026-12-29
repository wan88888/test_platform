<template>
  <div class="page-container">
    <div class="page-header">
      <h1 class="page-title">{{ isEdit ? '编辑缺陷' : '新建缺陷' }}</h1>
      <el-button @click="router.back()">
        <el-icon><Back /></el-icon>
        返回
      </el-button>
    </div>

    <el-result v-if="loadFailed" icon="error" title="加载缺陷详情失败">
      <template #extra>
        <el-button type="primary" @click="initialize">重试</el-button>
      </template>
    </el-result>
    <div v-else class="card-container">
      <el-alert v-if="!isEdit && route.query.origin" type="info" :closable="false" title="已带入失败记录，请选择对应的缺陷项目并核对描述。提交前请移除敏感信息。" />
      <el-form ref="formRef" :model="form" :rules="rules" label-width="110px" scroll-to-error :disabled="submitting || loading" v-loading="loading">
        <el-alert v-if="savedId" :closable="false" type="warning"
          :title="'缺陷 #' + savedId + ' 已保存，可重试未上传的附件，或移除后查看缺陷。'" />
        <template v-else>
        <el-row :gutter="16">
          <el-col :xs="24" :md="16">
            <el-form-item label="缺陷标题" prop="title">
              <el-input v-model="form.title" placeholder="请输入缺陷标题" maxlength="300" show-word-limit />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="8">
            <el-form-item label="所属项目" prop="project_id">
              <el-select
                v-model="form.project_id"
                :disabled="isEdit"
                filterable
                clearable
                placeholder="请选择项目"
                class="full-width"
                @change="handleProjectChange"
              >
                <el-option v-for="project in projects" :key="project.id" :label="project.name" :value="project.id" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="16">
          <el-col :xs="24" :md="6">
            <el-form-item label="版本">
              <el-select
                v-model="form.version_id"
                filterable
                clearable
                :disabled="!form.project_id"
                :placeholder="form.project_id ? '请选择版本' : '请先选择项目'"
                class="full-width"
              >
                <el-option v-for="version in versions" :key="version.id" :label="version.name" :value="version.id" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="6">
            <el-form-item label="模块" prop="module" required>
              <el-input v-model="form.module" placeholder="请输入模块名称" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="6">
            <el-form-item label="严重级别" prop="severity">
              <el-select v-model="form.severity" class="full-width">
                <el-option v-for="item in severityOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="6">
            <el-form-item label="优先级" prop="priority">
              <el-select v-model="form.priority" class="full-width">
                <el-option v-for="item in priorityOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="16">
          <el-col :xs="24" :md="8">
            <el-form-item label="缺陷类型" prop="defect_type" required>
              <el-select v-model="form.defect_type" clearable placeholder="请选择缺陷类型" class="full-width">
                <el-option v-for="item in defectTypeOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="8">
            <el-form-item label="来源">
              <el-select v-model="form.source" class="full-width">
                <el-option v-for="item in sourceOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="8">
            <el-form-item label="处理人">
              <el-select v-model="form.assignee_id" filterable clearable placeholder="请选择处理人" class="full-width">
                <el-option v-for="user in users" :key="user.id" :label="user.username || user.name" :value="user.id" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="缺陷描述">
          <el-input v-model="form.description" type="textarea" :rows="4" placeholder="描述缺陷现象、影响范围或上下文" />
        </el-form-item>
        <el-form-item label="复现步骤">
          <el-input v-model="form.reproduce_steps" type="textarea" :rows="4" placeholder="按步骤描述如何复现" />
        </el-form-item>

        <el-row :gutter="16">
          <el-col :xs="24" :md="12">
            <el-form-item label="预期结果">
              <el-input v-model="form.expected_result" type="textarea" :rows="3" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="12">
            <el-form-item label="实际结果">
              <el-input v-model="form.actual_result" type="textarea" :rows="3" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="期望修复时间">
          <el-date-picker
            v-model="form.due_at"
            type="datetime"
            value-format="YYYY-MM-DDTHH:mm:ss"
            placeholder="请选择时间"
          />
        </el-form-item>

        </template>
        <el-form-item label="附件">
          <div class="attachment-section">
            <el-upload
              :show-file-list="false"
              :auto-upload="false"
              multiple
              :accept="allowedAttachmentExtensions.join(',')"
              :on-change="handleFileChange"
            >
              <el-button>
                <el-icon><Upload /></el-icon>
                选择附件
              </el-button>
              <template #tip>
                <div class="upload-tip">
                  支持 {{ allowedAttachmentExtensions.join('、') }} 等格式，单个文件不超过 10MB；保存缺陷后自动上传
                </div>
              </template>
            </el-upload>

            <el-table v-if="attachmentRows.length" :data="attachmentRows" size="small" border class="attachment-table">
              <el-table-column label="文件名" prop="name" show-overflow-tooltip />
              <el-table-column label="大小" width="110" prop="sizeText" />
              <el-table-column label="状态" width="100">
                <template #default="{ row }">
                  <el-tag v-if="row.existing" size="small" type="info">已上传</el-tag>
                  <el-tag v-else size="small" type="warning">待上传</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="120" align="center">
                <template #default="{ row }">
                  <el-link v-if="row.existing" @click="downloadEvidence(row)" type="primary" :underline="false">查看</el-link>
                  <el-button v-else link type="danger" @click="removePendingFile(row.uid)">移除</el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </el-form-item>

        <div class="form-actions">
          <el-button @click="router.back()">取消</el-button>
          <el-button type="primary" :loading="submitting" @click="submitForm">{{ savedId ? (pendingFiles.length ? '重试上传' : '查看缺陷') : '保存' }}</el-button>
        </div>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { downloadEvidence } from '@/utils/executionEvidence'
import { taskDetail, kinds } from '@/stores/center'
import { useWorkspace } from '@/stores/workspace'
import { useAccess } from '@/stores/access'
import { useFormDraft } from '@/composables/useFormDraft'
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Back, Upload } from '@element-plus/icons-vue'
import api from '@/utils/api'
import { createDefect, getDefect, updateDefect, uploadDefectAttachment } from '@/api/defects'
import {
  defectTypeOptions,
  priorityOptions,
  severityOptions,
  sourceOptions
} from './options'

const route = useRoute()
const router = useRouter()
const formRef = ref()
const submitting = ref(false)
const savedId = ref(null)
const projects = ref([])
const versions = ref([])
const users = ref([])
const isEdit = computed(() => Boolean(route.params.id))

const pendingFiles = ref([])
const existingAttachments = ref([])

const maxAttachmentSize = 10 * 1024 * 1024
const allowedAttachmentExtensions = ['.txt', '.log', '.pdf', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.doc', '.docx', '.xls', '.xlsx', '.zip']

const nullableFields = ['project_id', 'version_id', 'assignee_id', 'due_at']

const access = useAccess()
const project = useWorkspace().project('projects', route.query.project)
const form = reactive({
  title: '',
  description: '',
  reproduce_steps: '',
  expected_result: '',
  actual_result: '',
  project_id: project && access.can('projects', project) ? project : '',
  version_id: '',
  module: '',
  severity: 'major',
  priority: 'p2',
  defect_type: '',
  source: 'manual',
  assignee_id: '',
  due_at: ''
})

const loading = ref(true)
const loadFailed = ref(false)
const { startDraft, finishDraft, markSaved } = useFormDraft(form, () => pendingFiles.value.length > 0)

const rules = {
  title: [{ required: true, message: '请输入缺陷标题', trigger: 'blur' }],
  project_id: [{ required: true, message: '请选择所属项目', trigger: 'change' }],
  module: [{ required: true, message: '请输入模块名称', trigger: 'blur' }],
  severity: [{ required: true, message: '请选择严重级别', trigger: 'change' }],
  priority: [{ required: true, message: '请选择优先级', trigger: 'change' }],
  defect_type: [{ required: true, message: '请选择缺陷类型', trigger: 'change' }]
}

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
const fetchVersions = async (projectId = form.project_id) => {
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

const handleProjectChange = async () => {
  form.version_id = ''
  await fetchVersions()
}

const loadDefect = async () => {
  if (!isEdit.value) return

  try {
    const response = await getDefect(route.params.id)
    const data = response.data || {}
    form.title = data.title || ''
    form.description = data.description || ''
    form.reproduce_steps = data.reproduce_steps || ''
    form.expected_result = data.expected_result || ''
    form.actual_result = data.actual_result || ''
    form.project_id = data.project?.id || ''
    form.version_id = data.version?.id || ''
    form.module = data.module || ''
    form.severity = data.severity || 'major'
    form.priority = data.priority || 'p2'
    form.defect_type = data.defect_type || ''
    form.source = data.source || 'manual'
    form.assignee_id = data.assignee?.id || ''
    form.due_at = data.due_at || ''
    existingAttachments.value = data.attachments || []
    await fetchVersions(data.project?.id || '')
  } catch (error) {
    ElMessage.error('加载缺陷详情失败')
    return false
  }
}

const buildPayload = () => {
  const payload = { ...form }

  nullableFields.forEach((field) => {
    if (payload[field] === '') {
      payload[field] = null
    }
  })

  return payload
}

const formatSize = (size) => {
  if (size == null) return '-'
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

const validateAttachment = (file) => {
  const fileName = file.name || ''
  const ext = fileName.includes('.') ? fileName.slice(fileName.lastIndexOf('.')).toLowerCase() : ''
  if (!allowedAttachmentExtensions.includes(ext)) {
    ElMessage.warning(`仅支持 ${allowedAttachmentExtensions.join('、')} 格式的附件`)
    return false
  }
  if (file.size > maxAttachmentSize) {
    ElMessage.warning('附件大小不能超过 10MB')
    return false
  }
  return true
}

const attachmentRows = computed(() => [
  ...existingAttachments.value.map((item) => ({
    uid: `existing-${item.id}`,
    name: item.name,
    sizeText: '-',
    existing: true,
    file: item.file
  })),
  ...pendingFiles.value.map((item) => ({
    uid: item.uid,
    name: item.name,
    sizeText: item.sizeText,
    existing: false
  }))
])

const handleFileChange = (uploadFile) => {
  const file = uploadFile?.raw
  if (!file) return
  if (!validateAttachment(file)) return
  const duplicated = pendingFiles.value.some(
    (item) => item.uid === uploadFile.uid || (item.name === file.name && item.size === file.size)
  )
  if (duplicated) {
    ElMessage.warning('该附件已添加')
    return
  }
  pendingFiles.value.push({
    uid: uploadFile.uid,
    name: file.name,
    size: file.size,
    sizeText: formatSize(file.size),
    raw: file
  })
}

const removePendingFile = (uid) => {
  const index = pendingFiles.value.findIndex((item) => item.uid === uid)
  if (index !== -1) pendingFiles.value.splice(index, 1)
}

const uploadPendingAttachments = async (defectId) => {
  if (!defectId || !pendingFiles.value.length) return
  const failed = []
  for (const item of pendingFiles.value) {
    const formData = new FormData()
    formData.append('file', item.raw)
    formData.append('name', item.name)
    try {
      const { data } = await uploadDefectAttachment(defectId, formData)
      existingAttachments.value.push(data)
    } catch (error) {
      failed.push(item)
    }
  }
  pendingFiles.value = failed
  if (failed.length) {
    ElMessage.warning(`部分附件上传失败：${failed.map(item => item.name).join('、')}`)
  }
}

const extractErrorMessage = (errorData) => {
  if (!errorData) return ''
  if (typeof errorData === 'string') return errorData
  if (Array.isArray(errorData)) return errorData[0] || ''

  const firstValue = Object.values(errorData)[0]
  if (Array.isArray(firstValue)) return firstValue[0] || ''
  if (typeof firstValue === 'string') return firstValue
  return ''
}

const submitForm = async () => {
  if (!formRef.value || submitting.value || loading.value) return
  submitting.value = true
  try {
    if (!savedId.value) {
      await formRef.value.validate()
      const payload = buildPayload()
      if (isEdit.value) {
        const id = route.params.id
        await updateDefect(id, payload)
        savedId.value = id
      } else {
        const response = await createDefect(payload)
        savedId.value = response.data.id
      }
      markSaved()
      ElMessage.success(isEdit.value ? '缺陷已更新' : '缺陷已创建')
    }
    await uploadPendingAttachments(savedId.value)
    if (pendingFiles.value.length) return
    finishDraft()
    await router.replace({ path: `/defects/${savedId.value}`, query: { ...route.query, origin: undefined } })
  } catch (error) {
    if (error?.response) {
      const message = extractErrorMessage(error.response.data) || '保存缺陷失败'
      ElMessage.error(message)
    }
  } finally {
    submitting.value = false
  }
}

const initialize = async () => {
  loading.value = true
  loadFailed.value = false
  await Promise.all([fetchProjects(), fetchUsers()])
  loadFailed.value = (await loadDefect()) === false
  if (!isEdit.value && route.query.origin) {
    try {
      const [kind, id] = String(route.query.origin).split(':')
      if (!kinds.includes(kind) || !/^\d+$/.test(id)) throw new Error()
      const { data } = await taskDetail(kind, id)
      if (data.status !== 'failed') throw new Error()
      const source = { api: 'api_testing', ui: 'ui_automation', suite: 'ui_automation', browser: 'ui_automation', app: 'app_automation' }
      Object.assign(form, {
        title: ('[执行失败] ' + data.title).slice(0, 300),
        project_id: '',
        source: source[kind] || 'manual',
        module: kind.toUpperCase(),
        description: '执行记录 ' + data.key + ' · ' + data.title + '\n/center/tasks?task=' + data.key,
        actual_result: data.reason || (data.failed ? data.failed + ' 项失败' : '执行失败')
      })
    } catch {
      loadFailed.value = true
    }
  }
  if (!loadFailed.value) {
    const restored = await startDraft()
    if (restored || !isEdit.value) await fetchVersions()
  }
  loading.value = false
}

onMounted(initialize)
</script>

<style lang="scss" scoped>
.full-width {
  width: 100%;
}

.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding-top: 12px;
}

.attachment-section {
  width: 100%;
}

.attachment-table {
  margin-top: 10px;
}

.upload-tip {
  margin-top: 4px;
  color: #909399;
  font-size: 12px;
  line-height: 1.5;
}
</style>
