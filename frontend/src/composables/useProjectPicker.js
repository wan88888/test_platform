import { onBeforeUnmount, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAccess } from '@/stores/access'
import { useWorkspace } from '@/stores/workspace'

// The page owns its filter and reload logic. The header delegates to the same handlers.
export function useProjectPicker(module, model, options, change, required = false, confirm = null) {
  const workspace = useWorkspace()
  const route = useRoute()
  const router = useRouter()
  const access = useAccess()
  const initial = workspace.project(module, route.query.project ?? (model.value || undefined))
  if (initial) model.value = initial
  else if (model.value) model.value = null

  const picker = {
    module,
    required,
    options: () => options.value,
    current: () => model.value,
    async select(id) {
      if (id === model.value || (!id && required)) return
      if (id && !workspace.project(module, id)) return
      // A search result belongs to the previous project. Clear its focus before loading a new one.
      if (route.query.request || route.query.focus) {
        const failure = await router.replace({ path: route.path, query: { project: id || 'all' } })
        if (!failure) workspace.remember(module, id)
        return
      }
      if (confirm && !(await confirm())) return
      model.value = id || null
      if (route.query.project && Number(route.query.project) !== id) {
        router.replace({ query: { ...route.query, project: id || 'all' } })
      }
      change?.(model.value)
    }
  }
  watch(model, (id) => workspace.remember(module, id ?? null), { flush: 'sync' })
  watch(
    () => access.projects,
    () => {
      if (!model.value || workspace.project(module, model.value)) return
      model.value = null
      // Never silently switch a required editor to another project on revocation.
      if (required) router.replace('/home')
      else change?.(null)
    }
  )
  onMounted(() => {
    workspace.picker = picker
    if (model.value || route.query.project) workspace.remember(module, model.value ?? null)
  })
  onBeforeUnmount(() => {
    if (workspace.picker === picker) workspace.picker = null
  })
  return picker.select
}
