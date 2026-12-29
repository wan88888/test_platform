<template>
  <main>
    <h1>{{ t('center.preferences') }}</h1>
    <el-alert v-if="center.unavailable" type="error" :title="t('center.loadError')" :closable="false" />
    <el-form v-if="form" :disabled="busy" label-position="top">
      <h2>{{ t('center.tasks') }}</h2>
      <el-form-item :label="t('center.scope')">
        <el-radio-group v-model="form.scope">
          <el-radio v-for="s in ['mine', 'all']" :key="s" :label="s">{{
            t('center.scopeLabels.' + s)
          }}</el-radio>
        </el-radio-group>
      </el-form-item>
      <el-form-item :label="t('center.interval')">
        <el-radio-group v-model="form.interval">
          <el-radio-button v-for="n in [5, 15, 30, 60]" :key="n" :label="n">{{ n }} s</el-radio-button>
        </el-radio-group>
      </el-form-item>
      <h2>{{ t('center.notifications') }}</h2>
      <el-form-item :label="t('center.history')">
        <el-radio-group v-model="form.notify">
          <el-radio v-for="s in ['all', 'failed', 'off']" :key="s" :label="s">{{
            t('center.notify.' + s)
          }}</el-radio>
        </el-radio-group>
      </el-form-item>
      <template v-if="form.notify !== 'off'">
        <el-form-item :label="t('center.modules')">
          <el-checkbox-group v-model="form.modules" :min="1">
            <el-checkbox v-for="kind in kinds" :key="kind" :label="kind">{{
              t('center.kinds.' + kind)
            }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item><el-switch v-model="form.toast" :active-text="t('center.toast')" /></el-form-item>
      </template>
      <el-button type="primary" :loading="busy" :disabled="!dirty" @click="save">{{
        t('center.save')
      }}</el-button>
      <el-button @click="reset">{{ t('center.reset') }}</el-button>
    </el-form>
  </main>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { useCenter, kinds } from '@/stores/center'
import { useUnsavedChanges } from '@/composables/useUnsavedChanges'

const center = useCenter()
const { t } = useI18n()
const form = ref(null)
const busy = ref(false)
const dirty = computed(() => !!form.value && JSON.stringify(form.value) !== JSON.stringify(center.options))
useUnsavedChanges(() => dirty.value)
watch(
  () => center.options,
  (value, previous) => {
    if (!value || !form.value || JSON.stringify(form.value) === JSON.stringify(previous))
      form.value = JSON.parse(JSON.stringify(value))
  },
  { immediate: true }
)

function reset() {
  form.value = { scope: 'mine', interval: 15, notify: 'all', modules: [...kinds], toast: true }
}
async function save() {
  busy.value = true
  if (await center.refresh('patch', form.value)) ElMessage.success(t('center.saved'))
  else ElMessage.error(t('center.loadError'))
  busy.value = false
}
</script>
<style scoped>
main {
  padding: 24px clamp(12px, 3vw, 42px);
  margin: auto;
  max-width: 920px;
  color: #192f50;
}
h1 {
  font-size: 24px;
  margin: 0 0 20px;
}
h2 {
  font-size: 17px;
  margin: 0 0 18px;
  border-bottom: 1px solid #edf0f6;
  padding-bottom: 14px;
}
.el-form {
  padding: 24px;
  background: white;
  border-radius: 14px;
  border: 1px solid #e4e9f1;
}
</style>
