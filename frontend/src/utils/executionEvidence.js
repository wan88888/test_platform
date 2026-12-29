import { ElMessage } from 'element-plus'
import i18n from '@/locales'
import api from '@/utils/api'

export async function downloadEvidence(item) {
  try {
    const path = new URL(item.file, location.origin).pathname
    if (!path.startsWith('/media/')) throw new Error()
    const { data } = await api.get(path, { baseURL: '/', responseType: 'blob' })
    const link = document.createElement('a')
    link.href = URL.createObjectURL(data)
    link.download = item.name
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 30000)
  } catch {
    ElMessage.error(i18n.global.t('flow.downloadError'))
  }
}

export async function saveExecution(row, values, endpoint) {
  const data = { ...values, revision: row.updated_at }
  const url = endpoint || '/executions/run_cases/' + row.id + '/update_status/'
  const method = endpoint ? 'post' : 'patch'
  if (!row.files?.length) return (await api({ url, method, data })).data
  const body = new FormData()
  for (const [key, value] of Object.entries(data)) {
    for (const part of Array.isArray(value) ? value : [value]) body.append(key, part)
  }
  row.files.forEach((file) => body.append('files', file))
  return (await api({ url, method, data: body, headers: { 'Content-Type': 'multipart/form-data' } })).data
}
