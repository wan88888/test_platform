import { computed, onBeforeUnmount, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { useI18n } from 'vue-i18n'

export function useUnsavedChanges(isDirty, message) {
  const { t } = useI18n()
  function beforeUnload(event) {
    event.preventDefault()
    event.returnValue = ''
  }
  const dirty = computed(isDirty)
  const detach = () => window.removeEventListener('beforeunload', beforeUnload)
  watch(
    dirty,
    (value) => {
      if (value) window.addEventListener('beforeunload', beforeUnload)
      else detach()
    },
    { immediate: true, flush: 'sync' }
  )
  onBeforeUnmount(detach)

  async function confirmLeave() {
    if (!dirty.value) return true
    try {
      await ElMessageBox.confirm(message?.() || t('common.unsavedChanges'), t('common.warning'), {
        confirmButtonText: t('common.leavePage'),
        cancelButtonText: t('common.stayOnPage'),
        type: 'warning'
      })
      return true
    } catch {
      return false
    }
  }
  onBeforeRouteLeave(confirmLeave)
  onBeforeRouteUpdate((to, from) => {
    const sameTarget =
      to.path === from.path &&
      ['origin', 'case', 'regression', 'focus', 'request', 'project'].every((key) => to.query[key] === from.query[key])
    return sameTarget || confirmLeave()
  })
  return confirmLeave
}
