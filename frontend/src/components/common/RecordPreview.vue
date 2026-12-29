<template>
  <el-button
    link
    type="primary"
    icon="View"
    :aria-label="t('flow.preview')"
    :title="t('flow.preview')"
    @click="show"
  />
  <el-drawer v-model="open" append-to-body destroy-on-close size="min(540px,96vw)" :title="title">
    <div v-loading="loading">
      <el-alert v-if="failed" :title="t('work.failed')" type="error" :closable="false" />
      <template v-for="[key, value] in fields" :key="key">
        <template v-if="value"
          ><strong>{{ key }}</strong>
          <p>{{ value }}</p></template
        >
      </template>
      <router-link
        v-if="item?.execution"
        :to="{
          path: '/ai-generation/executions/' + item.execution.plan,
          query: { case: item.execution.id, regression: id }
        }"
      >
        {{ item.execution.name }} / {{ item.execution.run }} →
      </router-link>
    </div>
    <template #footer>
      <el-button icon="Link" @click="copy">{{ t('flow.copy') }}</el-button>
      <el-button type="primary" @click="router.push({ path, query: route.query })">{{
        t('flow.view')
      }}</el-button>
    </template>
  </el-drawer>
</template>
<script setup>
import { ref, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '@/utils/api'
const props = defineProps({ kind: String, id: Number, title: String })
const router = useRouter()
const route = useRoute()
const { t } = useI18n()
const open = ref(false)
const item = ref(null)
const failed = ref(false)
const loading = ref(false)
const path = computed(() => (props.kind === 'case' ? '/ai-generation/testcases/' : '/defects/') + props.id)
const fields = computed(() => {
  const v = item.value || {}
  return [
    [t('execution.project'), v.project?.name],
    [t('testcase.caseDescription'), v.description],
    [t('flow.pre'), v.preconditions],
    [
      t('flow.steps'),
      v.step_details?.map((s) => s.step_number + '. ' + s.action + ' → ' + s.expected).join('\n') ||
        v.steps ||
        v.reproduce_steps
    ],
    [t('flow.expected'), v.expected_result],
    [t('flow.actual'), v.actual_result]
  ]
})
async function show() {
  open.value = true
  loading.value = true
  failed.value = false
  item.value = null
  try {
    item.value = (
      await api.get((props.kind === 'case' ? '/testcases/' : '/defects/defects/') + props.id + '/')
    ).data
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}
async function copy() {
  const url = new URL(router.resolve(path.value).href, location.origin).href
  try {
    await navigator.clipboard.writeText(url)
    ElMessage.success(t('flow.copied'))
  } catch {
    await ElMessageBox.alert(url, t('flow.copy')).catch(() => {})
  }
}
</script>
<style scoped>
p {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  line-height: 1.6;
  margin: 7px 0 24px;
  color: #435575;
}
</style>
