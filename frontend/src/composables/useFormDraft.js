import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessageBox } from 'element-plus'
import { useUserStore } from '@/stores/user'
import { useUnsavedChanges } from './useUnsavedChanges'

// 仅保留当前标签页、当前账号、当前记录的表单字段，不存储附件。
export function useFormDraft(form, hasFiles = () => false) {
  const { t } = useI18n()
  const route = useRoute()
  const key = `testhub:draft:${useUserStore().user.id}:${route.path}` + (route.query.origin ? ':' + route.query.origin : '')
  const baseline = ref(null)
  const snapshot = computed(() => JSON.stringify(form, (_, value) => value === undefined ? null : value))
  const changed = computed(() => baseline.value !== null && baseline.value !== snapshot.value)
  const stored = ref(false)

  function removeDraft() {
    stored.value = false
    try {
      sessionStorage.removeItem(key)
    } catch {
      // 禁用浏览器存储时仍保留离开提醒。
    }
  }

  watch(snapshot, value => {
    if (baseline.value === null) return
    if (!changed.value) return removeDraft()
    try {
      sessionStorage.setItem(key, value)
      stored.value = true
    } catch {
      removeDraft()
    }
  }, { flush: 'sync' })

  useUnsavedChanges(
    () => baseline.value !== null && (changed.value || hasFiles()),
    () => [
      changed.value && t(stored.value ? 'common.leaveWithDraft' : 'common.unsavedChanges'),
      hasFiles() && t('common.unsavedFiles')
    ].filter(Boolean).join(' ')
  )

  async function startDraft() {
    const initial = snapshot.value
    let draft
    try {
      draft = JSON.parse(sessionStorage.getItem(key))
    } catch {
      removeDraft()
    }
    if (draft && typeof draft === 'object' && JSON.stringify(draft) !== initial) {
      const restore = await ElMessageBox.confirm(t('common.restoreDraftPrompt'), t('common.tips'), {
        confirmButtonText: t('common.restoreDraft'),
        cancelButtonText: t('common.discardDraft'),
        closeOnClickModal: false,
        closeOnPressEscape: false,
        showClose: false
      }).catch(() => false)
      if (restore) {
        for (const name of Object.keys(form)) {
          if (Object.hasOwn(draft, name)) form[name] = draft[name]
        }
        baseline.value = initial
        stored.value = true
        return true
      }
    }
    removeDraft()
    baseline.value = initial
    return false
  }

  function finishDraft() {
    baseline.value = null
    removeDraft()
  }

  function markSaved() {
    baseline.value = snapshot.value
    removeDraft()
  }

  return { startDraft, finishDraft, markSaved }
}
