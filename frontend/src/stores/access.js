import { computed, onScopeDispose, ref, watch } from 'vue'
import { defineStore } from 'pinia'
import { useUserStore } from './user'
import api from '@/utils/api'

export const useAccess = defineStore('access', () => {
  const user = useUserStore()
  const projects = ref([])
  const ready = ref(false)
  const systemAdmin = ref(false)
  const grants = computed(() => new Map(projects.value.map(p => [p.module + '/' + p.id, p.permissions])))
  let generation = 0

  async function refresh() {
    const version = ++generation
    if (!user.user?.id) return
    try {
      const { data } = await api.get('/governance/access/')
      if (version !== generation) return
      projects.value = data.projects
      systemAdmin.value = data.system_admin
    } catch {
      if (version !== generation) return
      projects.value = []
      systemAdmin.value = false
    } finally {
      if (version === generation) ready.value = true
    }
  }

  watch(() => user.user?.id, () => {
    projects.value = []
    systemAdmin.value = false
    ready.value = false
    refresh()
  }, { immediate: true })

  window.addEventListener('focus', refresh)
  onScopeDispose(() => window.removeEventListener('focus', refresh))

  function can(module, project, permission = 'edit') {
    if (Array.isArray(project)) return project.length > 0 && project.every(p => can(module, p, permission))
    const id = project?.id ?? project
    return systemAdmin.value || !!grants.value.get(module + '/' + id)?.includes(permission)
  }

  return { ready, projects, systemAdmin, refresh, can }
})
