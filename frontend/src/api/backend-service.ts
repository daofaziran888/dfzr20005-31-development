import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  ChangeoverCandidates,
  EntryRow,
  OverviewResult,
  PageResult,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

export async function fetchChangeoverCandidates(
  sealing: string,
  shift: string,
): Promise<ChangeoverCandidates> {
  const query = new URLSearchParams({ 封口规格: sealing, 班次: shift }).toString()
  const response = await request(`/api/filling_line/changeover/candidates?${query}`)
  if (!response.ok) throw new Error('已点检产线检索失败')
  return await response.json()
}

export async function acceptChangeover(
  orderId: number,
  line: string,
  window: string,
): Promise<ActionResult> {
  const response = await request('/api/filling_line/changeover/accept', {
    method: 'POST',
    body: JSON.stringify({ 工单ID: orderId, 产线: line, 换线窗口: window }),
  })
  return await response.json()
}

export async function startChangeover(orderId: number): Promise<ActionResult> {
  const response = await request('/api/filling_line/changeover/start', {
    method: 'POST',
    body: JSON.stringify({ 工单ID: orderId }),
  })
  return await response.json()
}

export async function cancelChangeover(orderId: number): Promise<ActionResult> {
  const response = await request('/api/filling_line/changeover/cancel', {
    method: 'POST',
    body: JSON.stringify({ 工单ID: orderId }),
  })
  return await response.json()
}
