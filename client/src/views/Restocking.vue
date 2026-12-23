<script setup>
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency } from '../utils/currency'

const { t, currentCurrency, translateProductName } = useI18n()

const BUDGET_MAX = 100000
const BUDGET_STEP = 500

// Raw forecasts live in a ref; everything else is derived via computed
const forecasts = ref([])
const loading = ref(true)
const error = ref(null)
const budget = ref(25000)
const submitting = ref(false)
const submitError = ref(null)
const submittedOrder = ref(null)

const money = (amount) => formatCurrency(amount, currentCurrency.value)

/*
 * Recommendation rule:
 * 1. shortfall = max(forecasted_demand - current_demand, 0); items with no shortfall are skipped.
 * 2. Rank items with an 'increasing' trend first, then by shortfall (largest first).
 * 3. Walk the ranked list greedily, tracking the remaining budget. If the full shortfall
 *    fits, order all of it. Otherwise order the largest whole quantity that fits
 *    (floor(remaining / unit_cost)); if not even 1 unit fits, skip the item. Continue to
 *    the next item only while budget remains, since cheaper items may still fit.
 */
const recommendations = computed(() => {
  const ranked = forecasts.value
    .map(f => ({
      ...f,
      shortfall: Math.max((f.forecasted_demand || 0) - (f.current_demand || 0), 0)
    }))
    .filter(f => f.shortfall > 0 && f.unit_cost > 0)
    .sort((a, b) => {
      const aInc = a.trend === 'increasing' ? 1 : 0
      const bInc = b.trend === 'increasing' ? 1 : 0
      if (aInc !== bInc) return bInc - aInc
      return b.shortfall - a.shortfall
    })

  const result = []
  let remaining = budget.value
  for (const item of ranked) {
    if (remaining <= 0) break
    const quantity = Math.min(item.shortfall, Math.floor(remaining / item.unit_cost))
    if (quantity < 1) continue
    const lineCost = quantity * item.unit_cost
    remaining -= lineCost
    result.push({ ...item, quantity, lineCost })
  }
  return result
})

const totalCost = computed(() => recommendations.value.reduce((sum, i) => sum + i.lineCost, 0))
const remainingBudget = computed(() => budget.value - totalCost.value)

const loadForecasts = async () => {
  try {
    loading.value = true
    error.value = null
    forecasts.value = await api.getDemandForecasts()
  } catch (err) {
    error.value = t('restocking.loadError') + ': ' + err.message
    console.error('Load error:', err)
  } finally {
    loading.value = false
  }
}

const placeOrder = async () => {
  if (submitting.value || recommendations.value.length === 0) return
  submitting.value = true
  submitError.value = null
  submittedOrder.value = null
  try {
    submittedOrder.value = await api.createRestockOrder({
      budget: budget.value,
      items: recommendations.value.map(i => ({ item_sku: i.item_sku, quantity: i.quantity }))
    })
  } catch (err) {
    submitError.value = err.response?.data?.detail || t('restocking.submitError')
  } finally {
    submitting.value = false
  }
}

// Validate before parsing; fall back to the raw string for unparseable values
const formatDate = (dateString) => {
  const date = new Date(dateString)
  if (isNaN(date.getTime())) return dateString || ''
  const { currentLocale } = useI18n()
  return date.toLocaleDateString(currentLocale.value === 'ja' ? 'ja-JP' : 'en-US', {
    year: 'numeric', month: 'short', day: 'numeric'
  })
}

onMounted(loadForecasts)
</script>

<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.budget') }}</h3>
          <span class="budget-value">{{ money(budget) }}</span>
        </div>
        <input
          v-model.number="budget"
          type="range"
          min="0"
          :max="BUDGET_MAX"
          :step="BUDGET_STEP"
          class="budget-slider"
          :aria-label="t('restocking.budget')"
        />
        <div class="slider-scale">
          <span>{{ money(0) }}</span>
          <span>{{ money(BUDGET_MAX) }}</span>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommended') }} ({{ recommendations.length }})</h3>
        </div>

        <div v-if="recommendations.length === 0" class="empty-state">
          {{ t('restocking.empty') }}
        </div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.name') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th class="num">{{ t('restocking.table.quantity') }}</th>
                <th class="num">{{ t('restocking.table.unitCost') }}</th>
                <th class="num">{{ t('restocking.table.lineCost') }}</th>
                <th class="num">{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in recommendations" :key="item.item_sku">
                <td><strong>{{ item.item_sku }}</strong></td>
                <td>{{ translateProductName(item.item_name) }}</td>
                <td><span :class="['badge', item.trend]">{{ t(`trends.${item.trend}`) }}</span></td>
                <td class="num">{{ item.quantity }}</td>
                <td class="num">{{ money(item.unit_cost) }}</td>
                <td class="num">{{ money(item.lineCost) }}</td>
                <td class="num">{{ item.lead_time_days }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="summary">
          <div class="summary-item">
            <span class="summary-label">{{ t('restocking.totalCost') }}</span>
            <span class="summary-value">{{ money(totalCost) }}</span>
          </div>
          <div class="summary-item">
            <span class="summary-label">{{ t('restocking.budget') }}</span>
            <span class="summary-value">{{ money(budget) }}</span>
          </div>
          <div class="summary-item">
            <span class="summary-label">{{ t('restocking.remaining') }}</span>
            <span class="summary-value">{{ money(remainingBudget) }}</span>
          </div>
          <button
            class="place-order"
            :disabled="recommendations.length === 0 || submitting"
            @click="placeOrder"
          >
            {{ submitting ? t('restocking.submitting') : t('restocking.placeOrder') }}
          </button>
        </div>

        <div v-if="submittedOrder" class="message success-message" role="status">
          {{ t('restocking.success', { orderNumber: submittedOrder.order_number, date: formatDate(submittedOrder.expected_delivery_date) }) }}
          <router-link to="/orders">{{ t('restocking.viewOrders') }}</router-link>
        </div>
        <div v-if="submitError" class="message error-message" role="alert">{{ submitError }}</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.budget-value {
  font-size: 1.25rem;
  font-weight: 700;
  color: #0f172a;
}

.budget-slider {
  width: 100%;
  accent-color: #2563eb;
}

.slider-scale {
  display: flex;
  justify-content: space-between;
  font-size: 0.75rem;
  color: #64748b;
}

.num {
  text-align: right;
}

.empty-state {
  padding: 1.5rem;
  text-align: center;
  color: #64748b;
}

.summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2rem;
  margin-top: 1rem;
  padding-top: 1rem;
  border-top: 1px solid #e2e8f0;
}

.summary-item {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.summary-label {
  font-size: 0.75rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
}

.summary-value {
  font-size: 1.125rem;
  font-weight: 700;
  color: #0f172a;
}

.place-order {
  margin-left: auto;
  padding: 0.625rem 1.25rem;
  background: #0f172a;
  color: white;
  border: none;
  border-radius: 6px;
  font-weight: 600;
  cursor: pointer;
}

.place-order:hover:not(:disabled) {
  background: #1e293b;
}

.place-order:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}

.message {
  margin-top: 1rem;
  padding: 0.75rem 1rem;
  border-radius: 6px;
  font-size: 0.875rem;
}

.success-message {
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  color: #166534;
}

.success-message a {
  margin-left: 0.5rem;
  color: #2563eb;
  font-weight: 600;
}

.error-message {
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #991b1b;
}
</style>
