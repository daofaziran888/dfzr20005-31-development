<template>
  <section class="changeover-panel" data-testid="changeover-panel">
    <h3>换线办理 · 按最近点检找产线</h3>
    <p class="panel-desc">
      选择待办理工单，按封口规格和班次检索已点检产线；办理换线受理凭证后，凭当前有效点检实际开工。
    </p>

    <form class="filter-bar" @submit.prevent="search">
      <label class="filter-item">
        <span>待办理工单</span>
        <select v-model="selectedOrderId" data-testid="changeover-order" @change="prefillFromOrder">
          <option value="">请选择工单</option>
          <option v-for="order in pendingOrders" :key="String(order.id)" :value="String(order.id)">
            #{{ order.id }} {{ order.瓶型规格 }}／{{ order.封口规格 }}／{{ order.班次 }}
          </option>
        </select>
      </label>
      <label class="filter-item">
        <span>封口规格</span>
        <input v-model="sealing" data-testid="changeover-sealing" placeholder="按封口规格检索" />
      </label>
      <label class="filter-item">
        <span>班次</span>
        <input v-model="shift" data-testid="changeover-shift" placeholder="按班次检索" />
      </label>
      <button class="btn" data-testid="changeover-search" type="submit">检索已点检产线</button>
    </form>

    <table v-if="searched" class="data-table" data-testid="candidate-table">
      <thead>
        <tr>
          <th>产线</th>
          <th>适用瓶型</th>
          <th>封口规格</th>
          <th>班次</th>
          <th>最近点检</th>
          <th>点检状态</th>
          <th>已占用窗口</th>
          <th>办理换线</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="cand in candidates" :key="cand.产线 + cand.适用瓶型" :data-testid="'candidate-' + cand.产线">
          <td>{{ cand.产线 }}</td>
          <td>{{ cand.适用瓶型 }}</td>
          <td>{{ cand.封口规格 }}</td>
          <td>{{ cand.班次 }}</td>
          <td>{{ cand.点检编号 }}（{{ cand.点检时间 }}）</td>
          <td>
            <span :class="cand.可办理 ? 'tag ok' : 'tag bad'">
              {{ cand.点检状态 }}{{ cand.可办理 ? '·可授权开工' : '·不能授权开工' }}
            </span>
          </td>
          <td>{{ cand.已占用窗口.length ? cand.已占用窗口.join('、') : '—' }}</td>
          <td class="row-actions">
            <input
              v-model="windows[cand.产线]"
              class="window-input"
              :data-testid="'window-' + cand.产线"
              placeholder="换线窗口"
            />
            <button
              class="link"
              type="button"
              :data-testid="'accept-' + cand.产线"
              @click="accept(cand)"
            >
              办理换线
            </button>
          </td>
        </tr>
        <tr v-if="!candidates.length">
          <td colspan="8" class="empty-state">没有匹配的已点检产线，请调整封口规格或班次</td>
        </tr>
      </tbody>
    </table>

    <h4>待开工工单（凭换线受理凭证开工）</h4>
    <table class="data-table" data-testid="ready-table">
      <thead>
        <tr>
          <th>工单</th>
          <th>瓶型规格</th>
          <th>封口规格</th>
          <th>班次</th>
          <th>目标产线</th>
          <th>换线窗口</th>
          <th>换线凭证</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="order in readyOrders" :key="String(order.id)" :data-testid="'ready-' + order.id">
          <td>#{{ order.id }}</td>
          <td>{{ order.瓶型规格 }}</td>
          <td>{{ order.封口规格 }}</td>
          <td>{{ order.班次 }}</td>
          <td>{{ order.目标产线 }}</td>
          <td>{{ order.换线窗口 }}</td>
          <td>{{ order.换线凭证 }}</td>
          <td class="row-actions">
            <button class="link" type="button" :data-testid="'start-' + order.id" @click="start(order)">
              实际开工
            </button>
            <button class="link" type="button" :data-testid="'cancel-' + order.id" @click="cancel(order)">
              取消换线
            </button>
          </td>
        </tr>
        <tr v-if="!readyOrders.length">
          <td colspan="8" class="empty-state">暂无待开工工单</td>
        </tr>
      </tbody>
    </table>

    <p v-if="message" class="panel-message" :class="{ bad: failed }" data-testid="changeover-message">
      {{ message }}
    </p>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

import {
  acceptChangeover,
  cancelChangeover,
  fetchChangeoverCandidates,
  startChangeover,
} from '@/api/backend-service'
import type { ChangeoverCandidate, EntryRow } from '@/data/types'

const props = defineProps<{ rows: EntryRow[]; onChanged: () => unknown }>()

const selectedOrderId = ref('')
const sealing = ref('')
const shift = ref('')
const searched = ref(false)
const candidates = ref<ChangeoverCandidate[]>([])
const windows = ref<Record<string, string>>({})
const message = ref('')
const failed = ref(false)

const pendingOrders = computed(() => props.rows.filter((row) => row.status === '待办理'))
const readyOrders = computed(() => props.rows.filter((row) => row.status === '待开工'))

function prefillFromOrder() {
  const order = pendingOrders.value.find((row) => String(row.id) === selectedOrderId.value)
  if (order) {
    sealing.value = String(order.封口规格 ?? '')
    shift.value = String(order.班次 ?? '')
    void search()
  }
}

async function search() {
  message.value = ''
  failed.value = false
  try {
    const payload = await fetchChangeoverCandidates(sealing.value, shift.value)
    candidates.value = payload.items
    searched.value = true
  } catch (error) {
    failed.value = true
    message.value = error instanceof Error ? error.message : '已点检产线检索失败'
  }
}

async function accept(cand: ChangeoverCandidate) {
  message.value = ''
  failed.value = false
  if (!selectedOrderId.value) {
    failed.value = true
    message.value = '请先选择待办理工单'
    return
  }
  try {
    const result = await acceptChangeover(
      Number(selectedOrderId.value),
      cand.产线,
      (windows.value[cand.产线] ?? '').trim(),
    )
    failed.value = !result.ok
    message.value = result.message
    if (result.ok) {
      windows.value[cand.产线] = ''
      await props.onChanged()
      await search()
    }
  } catch (error) {
    failed.value = true
    message.value = error instanceof Error ? error.message : '办理换线失败'
  }
}

async function start(order: EntryRow) {
  message.value = ''
  failed.value = false
  try {
    const result = await startChangeover(Number(order.id))
    failed.value = !result.ok
    message.value = result.message
    if (result.ok) await props.onChanged()
  } catch (error) {
    failed.value = true
    message.value = error instanceof Error ? error.message : '实际开工失败'
  }
}

async function cancel(order: EntryRow) {
  message.value = ''
  failed.value = false
  try {
    const result = await cancelChangeover(Number(order.id))
    failed.value = !result.ok
    message.value = result.message
    if (result.ok) await props.onChanged()
  } catch (error) {
    failed.value = true
    message.value = error instanceof Error ? error.message : '取消换线失败'
  }
}
</script>
