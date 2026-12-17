import {goLogin} from '../../core/login-entry.js'
import {orderSync} from '../../core/order-sync.js'
export const API_BASE = localStorage.getItem('after_sales_api_base') || ''

export async function apiRequest(path, options = {}) {
  if((!options.method||options.method==='GET')&&/^\/api\/(orders|offline-orders|payment-requests|refunds|admin\/offline-orders)(?:\?|$)/.test(path))path+=(path.includes('?')?'&':'?')+'compact=1'+(path.startsWith('/api/admin/')?'':'&pageSize=100');

  const session = JSON.parse(sessionStorage.getItem('after_sales_session_v1') || '{}')
  const send=()=>PlatformUI.request(`${API_BASE}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(session.token ? { Authorization: `Bearer ${session.token}` } : {}), ...(orderSync.headers(path,options,window.orderVersionFor||(()=>null))||{}), ...(options.headers || {}) }
  });
  try {const result=await orderSync.writing(options,send);if(['POST','PUT'].includes(options.method)&&path.startsWith('/api/orders')&&(options.feedback!==false||path.endsWith('/messages-read')))window.ServiceOrderPage?.saved(path,result);return result;} catch(error) {
    if(path!=='/api/login' && /请先登录/.test(error.message)){sessionStorage.removeItem('after_sales_session_v1');goLogin()}
    throw error
  }
}

export async function cloudCall(action, payload = {}) {
  if (action === 'login') return apiRequest('/api/login', { method: 'POST', body: JSON.stringify(payload) })
  if (action === 'listOrders') return apiRequest('/api/orders')
  if (action === 'findByTracking') return apiRequest(`/api/orders/by-tracking/${encodeURIComponent(payload.trackingNo)}`)
  if (action === 'createOrder') return apiRequest('/api/orders', { method: 'POST', body: JSON.stringify(payload.order || {}) })
  if (action === 'updateOrder') return apiRequest(`/api/orders/${encodeURIComponent(payload.id)}`, { method: 'PUT', ...(payload.expectedVersion?{headers:{'If-Match':payload.expectedVersion}}:{}), body: JSON.stringify({ ...(payload.changes || {}), logText: payload.log && payload.log.text }) })
  if (action === 'confirmPayment') return apiRequest(`/api/orders/${encodeURIComponent(payload.id)}/confirm-payment`, { method: 'POST', body: JSON.stringify(payload) })
  if (action === 'recordCharge') return apiRequest(`/api/orders/${encodeURIComponent(payload.id)}/record-charge`, { method: 'POST', body: JSON.stringify(payload) })
  if (action === 'shipOrder') return apiRequest(`/api/orders/${encodeURIComponent(payload.id)}/ship`, { method: 'POST', body: JSON.stringify(payload) })
  if (action === 'assignSupplier') return apiRequest(`/api/orders/${encodeURIComponent(payload.id)}/assign-supplier`, { method: 'POST', body: JSON.stringify(payload) })
  if (action === 'approveExternal') return apiRequest(`/api/orders/${encodeURIComponent(payload.id)}/approve-external`, { method: 'POST', body: JSON.stringify(payload) })
  if (action === 'completeExternal') return apiRequest(`/api/orders/${encodeURIComponent(payload.id)}/complete-external`, { method: 'POST', body: '{}' })
  throw new Error('未知接口')
}
