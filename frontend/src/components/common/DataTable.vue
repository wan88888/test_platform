<template>
  <div class="data-table">
    <div class="table-tools">
      <slot name="presets" />
      <el-tag
        v-for="(view, i) in prefs.views"
        :key="view.name"
        closable
        class="saved-view"
        @click="apply(view)"
        @close="prefs.views.splice(i, 1)"
        >{{ view.name }}</el-tag
      >
      <el-button text icon="Plus" @click="saveView">{{ t('flow.saveView') }}</el-button>
      <span class="spacer" />
      <template v-if="selection.length">
        <small>{{ t('flow.selected', { count: selection.length }) }}</small>
        <el-button link type="primary" @click="clear">{{ t('flow.clear') }}</el-button>
        <slot name="bulk" />
      </template>
      <el-switch v-model="prefs.compact" :active-text="t('flow.compact')" size="small" />
      <el-popover trigger="click" placement="bottom-end" width="210">
        <template #reference
          ><el-button icon="Setting" text>{{ t('flow.columns') }}</el-button></template
        >
        <el-checkbox-group v-model="prefs.visible" class="column-picker">
          <el-checkbox v-for="(label, key) in columns" :key="key" :label="key">{{ label }}</el-checkbox>
        </el-checkbox-group>
        <el-button link type="primary" @click="reset">{{ t('flow.reset') }}</el-button>
      </el-popover>
    </div>
    <div class="grid-body">
      <el-table
        ref="table"
        v-bind="$attrs"
        :data="data"
        row-key="id"
        border
        :size="prefs.compact ? 'small' : 'default'"
        @selection-change="onSelection"
        @header-dragend="resize"
      >
        <slot :shown="shown" :column="column" />
        <template v-if="$slots.empty" #empty><slot name="empty" /></template>
      </el-table>
    </div>
  </div>
</template>
<script setup>
import { ref, watch, computed } from 'vue'
import { useUserStore } from '@/stores/user'
import { useAccess } from '@/stores/access'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
defineOptions({ inheritAttrs: false })
const props = defineProps({
  module: { type: String, default: 'projects' },
  name: { type: String, required: true },
  columns: { type: Object, required: true },
  filters: { type: Object, required: true },
  data: Array,
  selectionLimit: Number,
  selection: { type: Array, default: () => [] }
})
const emit = defineEmits(['apply', 'selection-change', 'limit'])
const user = useUserStore()
const access = useAccess()
const { t } = useI18n()
const table = ref()
const key = computed(() => 'testhub:table:' + user.user?.id + ':' + props.name)
const prefs = ref({})
watch(
  key,
  (value) => {
    let saved
    try {
      saved = JSON.parse(localStorage.getItem(value))
    } catch {
      /* private browsing */
    }
    prefs.value = {
      compact: !!saved?.compact,
      visible: Array.isArray(saved?.visible) ? saved.visible : Object.keys(props.columns),
      widths: saved?.widths || {},
      views: Array.isArray(saved?.views) ? saved.views.filter((v) => v?.name && v.filters) : []
    }
  },
  { immediate: true }
)
watch(
  prefs,
  (state) => {
    try {
      if (user.user?.id) localStorage.setItem(key.value, JSON.stringify(state))
    } catch {
      /* memory only */
    }
  },
  { deep: true }
)
const shown = (key) => prefs.value.visible.includes(key)
function column(key, width) {
  const custom = prefs.value.widths[key]
  return { columnKey: key, label: props.columns[key], width: Number.isFinite(custom) ? custom : width }
}
function resize(width, _, col) {
  if (col.columnKey) prefs.value.widths[col.columnKey] = Math.max(65, Math.round(width))
}
function reset() {
  prefs.value.visible = Object.keys(props.columns)
  prefs.value.widths = {}
  prefs.value.compact = false
}
let trimming = false
function onSelection(rows) {
  if (trimming) return
  if (props.selectionLimit && rows.length > props.selectionLimit) {
    trimming = true
    try {
      for (const row of rows.slice(props.selectionLimit)) table.value.toggleRowSelection(row, false)
    } finally {
      trimming = false
    }
    emit('limit')
    rows = rows.slice(0, props.selectionLimit)
  }
  emit('selection-change', rows)
}
function clear() {
  table.value?.clearSelection()
}
defineExpose({ clear })
// Pagination does not change the selection scope. Any new filter or permission change does.
watch(() => props.filters, clear, { deep: true, flush: 'sync' })
watch(
  () =>
    access.projects
      .filter((p) => p.module === props.module)
      .map((p) => [p.id, p.permissions])
      .join('|'),
  clear
)

async function saveView() {
  const result = await ElMessageBox.prompt(t('flow.name'), t('flow.saveView'), {
    inputValidator: (value) => {
      const name = value?.trim()
      if (!name || name.length > 40) return t('flow.name') + ' (1–40)'
      return prefs.value.views.some((v) => v.name === name) ? t('flow.duplicate') : true
    }
  }).catch(() => null)
  if (!result) return
  const view = { name: result.value.trim(), filters: { ...props.filters } }
  prefs.value.views.push(view)
  apply(view)
}
function apply(view) {
  const fields = view.filters
  if (
    fields.project &&
    !access.projects.some((p) => p.module === props.module && p.id === Number(fields.project))
  ) {
    return ElMessage.warning(t('flow.invalid'))
  }
  const values = {}
  for (const k of Object.keys(props.filters)) values[k] = fields[k] ?? ''
  emit('apply', values)
}
</script>
<style scoped>
.data-table {
  display: flex;
  flex-direction: column;
  min-height: 0;
  min-width: 0;
}
.table-tools {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 8px 0;
  color: #53617b;
}
.table-tools .el-button {
  margin: 0;
}
.saved-view {
  cursor: pointer;
}
.spacer {
  flex: 1;
}
.column-picker {
  display: grid;
  margin-bottom: 10px;
}
.grid-body {
  min-height: 0;
  min-width: 0;
  flex: 1;
}
</style>
