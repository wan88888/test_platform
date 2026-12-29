<template>
  <el-dialog
    :model-value="!!center.check"
    :title="t('center.preflight')"
    width="min(480px,94vw)"
    append-to-body
    :close-on-click-modal="false"
    @close="center.finish()"
  >
    <div v-loading="loading" class="checks">
      <el-alert v-if="failed" type="error" :closable="false" :title="t('center.loadError')" />
      <div v-for="item in result?.checks" :key="item.code" class="check">
        <el-icon :class="item.level"
          ><CircleCheckFilled v-if="item.level === 'ok'" /><WarningFilled v-else
        /></el-icon>
        <div>
          <strong>{{ t('center.checks.' + item.code) }}</strong>
          <div v-if="item.level !== 'ok'">{{ t('center.issues.' + item.code) }}</div>
          <small v-if="item.info">{{ item.info }}</small>
        </div>
        <router-link
          v-if="item.level !== 'ok' && links[item.code]"
          :to="links[item.code]"
          @click="center.finish()"
        >
          {{ t('center.configure') }}
        </router-link>
      </div>
      <p v-if="center.check?.params.retry_execution">{{ t('center.onlyFailed') }}</p>
      <p v-if="center.check?.kind === 'app'">
        {{ t('center.deviceSelected') }} {{ center.check.params.device_id }}
      </p>
      <p>{{ t('center.background') }}</p>
    </div>
    <template #footer>
      <el-button @click="center.finish()">{{ t('center.cancel') }}</el-button>
      <el-button :disabled="loading" @click="validate">{{ t('center.recheck') }}</el-button>
      <el-button type="primary" :disabled="loading || !result?.passed" @click="center.finish(true)">{{
        t('center.start')
      }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import api from '@/utils/api'
import { useCenter } from '@/stores/center'

const center = useCenter()
const { t } = useI18n()
const route = useRoute()
const result = ref(null)
const loading = ref(false)
const failed = ref(false)
const links = {
  environment: '/api-testing/environments',
  variables: '/api-testing/environments',
  requests: '/api-testing/automation',
  retry: '/api-testing/automation',
  steps: '/ui-automation/test-cases',
  flow: '/app-automation/test-cases',
  device: '/app-automation/devices',
  busy: '/app-automation/devices'
}

async function validate() {
  const target = center.check
  if (!target) return
  result.value = null
  loading.value = true
  failed.value = false
  try {
    const { data } = await api.post(`/governance/preflight/${target.kind}/${target.id}/`, target.params)
    if (target === center.check) result.value = data
  } catch {
    if (target === center.check) failed.value = true
  } finally {
    if (target === center.check) loading.value = false
  }
}
watch(() => center.check, validate, { immediate: true })
onBeforeUnmount(() => center.finish())
watch(
  () => route.fullPath,
  () => center.finish()
)
</script>

<style scoped>
.checks {
  min-height: 98px;
}
.check {
  padding: 14px 0;
  display: flex;
  align-items: flex-start;
  gap: 10px;
  line-height: 1.65;
  border-bottom: 1px solid #edf0f6;
}
.check div {
  overflow-wrap: anywhere;
}
.check a {
  flex: none;
  margin-left: auto;
  color: #3863e4;
}
.check .el-icon {
  margin-top: 3px;
  font-size: 18px;
}
.ok {
  color: #139776;
}
.error {
  color: #d24848;
}
.warning {
  color: #c57e19;
}
small,
p {
  color: #64748b;
}
</style>
