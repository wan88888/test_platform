<template>
  <section class="access">
    <header>
      <h2>项目权限与审计</h2>
      <el-button @click="reload">刷新</el-button>
    </header>
    <el-card shadow="never">
      <div class="filters">
        <el-select v-model="module" placeholder="全部模块" clearable style="width: 170px" @change="projectKey = ''">
          <el-option v-for="(name, key) in modules" :key="key" :label="name" :value="key" />
        </el-select>
        <el-select v-model="projectKey" placeholder="选择项目" filterable clearable style="width: 320px">
          <el-option v-for="item in choices" :key="keyOf(item)" :value="keyOf(item)"
                     :label="modules[item.module] + ' / ' + item.name" />
        </el-select>
        <el-tag v-if="project" type="info">我的角色 · {{ roles[project.role] }}</el-tag>
      </div>
      <el-tabs v-model="tab">
        <el-tab-pane label="项目成员" name="members">
          <p>观察者可查看项目，开发者还可执行测试，测试员还可编辑用例和定时任务。管理员和负责人可管理成员、敏感配置及请求历史。</p>
          <el-empty v-if="!canManage" :description="project ? '仅负责人和管理员可调整成员角色' : '请选择要管理的项目'" />
          <template v-else>
            <div class="filters">
              <el-select v-model="newUser" filterable remote clearable :remote-method="searchUsers"
                         placeholder="输入用户名查找成员" style="width: 260px">
                <el-option v-for="u in users" :key="u.id" :value="u.id" :label="u.display_name + ' (' + u.username + ')'" />
              </el-select>
              <el-select v-model="newRole" style="width: 140px">
                <el-option v-for="r in assignable" :key="r" :value="r" :label="roles[r]" />
              </el-select>
              <el-button type="primary" :disabled="!newUser || busy" @click="save('post', newUser, newRole)">添加成员</el-button>
            </div>
            <el-table :data="members" v-loading="busy">
              <el-table-column label="姓名" prop="name" />
              <el-table-column label="账号" prop="username" />
              <el-table-column label="项目角色" width="185">
                <template #default="{ row }">
                  <el-tag v-if="row.role === 'owner'">负责人</el-tag>
                  <el-select v-else :model-value="row.role" @change="role => save('patch', row.user_id, role)">
                    <el-option v-for="r in assignable" :key="r" :value="r" :label="roles[r]" />
                  </el-select>
                </template>
              </el-table-column>
              <el-table-column width="110" label="操作">
                <template #default="{ row }">
                  <el-button v-if="row.role !== 'owner'" link type="danger" @click="save('delete', row.user_id)">移除</el-button>
                </template>
              </el-table-column>
            </el-table>
          </template>
        </el-tab-pane>
        <el-tab-pane label="操作审计" name="audit">
          <p>显示你有管理权限的项目记录。系统管理员可清除项目筛选，查看全平台记录。</p>
          <div v-if="access.systemAdmin" class="archive-status">
            <span>全平台归档 · {{ modes[archive.mode] || '状态未知' }}</span>
            <el-tag v-if="archive.pending != null" :type="archive.pending ? 'warning' : 'success'">
              待归档 {{ archive.pending }} 条
            </el-tag>
            <el-button size="small" :loading="verifying" @click="loadArchive(true)">核验签名链与业务记录</el-button>
            <el-tag v-if="archive.verification" :type="archive.verification === 'passed' ? 'success' : 'danger'">
              {{ checks[archive.verification] }}
              <span v-if="archive.count != null"> · {{ archive.count }} 条</span>
            </el-tag>
          </div>
          <el-table :data="events" v-loading="busy">
            <el-table-column label="时间" width="175">
              <template #default="{ row }">{{ dayjs(row.created_at).format('YYYY-MM-DD HH:mm:ss') }}</template>
            </el-table-column>
            <el-table-column label="归档" width="90">
              <template #default="{ row }">
                <el-tag :type="row.archived_at ? 'success' : 'warning'" size="small">{{ row.archived_at ? '已归档' : '待归档' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作人" prop="actor" show-overflow-tooltip />
            <el-table-column label="项目" show-overflow-tooltip>
              <template #default="{ row }">{{ projectNames[keyOf(row)] || row.module }}</template>
            </el-table-column>
            <el-table-column label="操作" min-width="215" show-overflow-tooltip>
              <template #default="{ row }">
                {{ row.method }} {{ row.resource.replace(/View(Set)?$/, '') }} {{ row.resource_id }} · {{ row.action }}
              </template>
            </el-table-column>
            <el-table-column label="变更详情" min-width="155">
              <template #default="{ row }">
                <span v-if="row.details.change === 'assigned'">分配设备</span>
                <span v-else-if="row.details.change === 'released'">回收设备，暂停 {{ row.details.paused_tasks }} 个任务</span>
                <span v-else-if="row.details.user_id">#{{ row.details.user_id }}
                  {{ roles[row.details.previous_role] || '未加入' }} → {{ roles[row.details.role] || '移除' }}</span>
                <span v-else-if="row.details.added">
                  新增 {{ row.details.added.length }} 人，移除 {{ row.details.removed.length }} 人
                </span>
                <span v-else-if="row.details.deleted_count != null">删除 {{ row.details.deleted_count }} 条</span>
              </template>
            </el-table-column>
            <el-table-column label="结果" width="110">
              <template #default="{ row }">
                <el-tag :type="row.status < 400 ? 'success' : 'danger'">{{ row.status }} {{ row.status < 400 ? '成功' : '失败' }}</el-tag>
              </template>
            </el-table-column>
          </el-table>
          <el-pagination v-model:current-page="page" :total="total" :page-size="30" layout="total, prev, pager, next" />
        </el-tab-pane>
      </el-tabs>
    </el-card>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import dayjs from 'dayjs'
import api from '@/utils/api'
import { useAccess } from '@/stores/access'

const access = useAccess()
const modules = { projects: '测试管理', api: '接口测试', ui: 'UI 自动化', app: 'APP 自动化', perf: '性能测试' }
const roles = { owner: '负责人', admin: '管理员', tester: '测试员', developer: '开发者', viewer: '观察者' }
const assignable = Object.keys(roles).filter(k => k !== 'owner')
const keyOf = p => p.module + '/' + (p.project_id ?? p.id)
const module = ref('')
const projectKey = ref(useRoute().query.project || '')
const tab = ref('members')
const busy = ref(false)
const members = ref([])
const events = ref([])
const users = ref([])
const newUser = ref(null)
const newRole = ref('tester')
const page = ref(1)
const total = ref(0)
const choices = computed(() => access.projects.filter(p => !module.value || p.module === module.value))
const project = computed(() => choices.value.find(p => keyOf(p) === projectKey.value))
const projectNames = computed(() => Object.fromEntries(access.projects.map(p => [keyOf(p), p.name])))
const canManage = computed(() => project.value?.permissions.includes('manage'))
const membersUrl = computed(() => '/governance/projects/' + projectKey.value + '/members/')
const modes = { remote: '独立服务', local: '本地开发存储', unconfigured: '未配置' }
const checks = { passed: '核验通过', pending: '请先补投待归档记录', mismatch: '数据不一致，请检查归档与业务记录', unavailable: '暂时无法核验' }
const archive = ref({})
const verifying = ref(false)
let archiveRequest = 0

async function loadArchive(verify = false) {
  const version = ++archiveRequest
  verifying.value = verify
  try {
    const { data } = await api.get('/governance/audit/archive/', { params: verify ? { verify: 1 } : {} })
    if (version === archiveRequest) archive.value = data
  } catch {
    if (version === archiveRequest) archive.value = { verification: 'unavailable' }
  } finally {
    if (version === archiveRequest) verifying.value = false
  }
}

let sequence = 0

async function load() {
  const version = ++sequence
  members.value = []
  events.value = []
  busy.value = true
  try {
    if (tab.value === 'audit') {
      if (access.systemAdmin) loadArchive()
      const params = { page: page.value, module: project.value?.module || module.value, project_id: project.value?.id }
      const { data } = await api.get('/governance/audit/', { params })
      if (version !== sequence) return
      events.value = data.results
      total.value = data.count
    } else if (canManage.value) {
      const { data } = await api.get(membersUrl.value)
      if (version === sequence) members.value = data
    }
  } catch {
    if (version === sequence) {
      total.value = 0
      ElMessage.error('加载失败，请刷新权限后重试')
    }
  } finally {
    if (version === sequence) busy.value = false
  }
}

async function searchUsers(query) {
  if (!query.trim()) return
  const { data } = await api.get('/users/', { params: { search: query } })
  users.value = (data.results || data).filter(u => !members.value.some(m => m.user_id === u.id))
}

async function save(method, id, role) {
  const url = membersUrl.value
  const action = method === 'delete' ? '移除成员' : '设置角色为' + roles[role]
  try {
    await ElMessageBox.confirm(project.value.name + ' · 成员 #' + id + '，确认' + action + '？', '变更项目权限')
    if (url !== membersUrl.value) return
    await api({ method, url, data: { user_id: id, role } })
    ElMessage.success('项目权限已更新')
    await reload()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error('权限变更失败，请刷新后重试')
  }
}

async function reload() {
  await access.refresh()
  if (!project.value) await load()
}

watch([project, module, tab], () => {
  newUser.value = null
  users.value = []
  if (page.value === 1) load()
  else page.value = 1
}, { immediate: true })
watch(page, load)
</script>

<style scoped>
.archive-status { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
.access { max-width: 1380px; margin: 0 auto; }
header, .filters { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 18px; }
header { justify-content: space-between; }
h2 { margin: 0; font-size: 20px; }
p { margin: 0 0 20px; line-height: 1.7; font-size: 14px; color: var(--el-text-color-regular); }
.el-pagination { margin-top: 20px; justify-content: flex-end; }
</style>
