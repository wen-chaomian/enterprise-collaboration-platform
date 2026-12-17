import {requestJSON} from '../core/http.js'
import {install as list_sort} from './list-sort.js'
import {install as beijing_time} from './beijing-time.js'
import {install as ui_feedback} from './ui-feedback.js'
import {install as attachments} from './attachments.js'
import {install as order_videos} from './order-videos.js'
import {install as order_communication} from './order-communication.js'
import {install as repair_workspace_export} from './repair-workspace-export.js'
import {install as order_list} from './order-list.js'
import {install as list_pagination} from './list-pagination.js'
import {install as repair_order_delete} from './repair-order-delete.js'
import {install as repair_drafts} from './repair-drafts.js'
import {install as workspace_compact} from './workspace-compact.js'
const business=new Set(['service','repair','finance','purchase','cashier','admin','tax'])
const media=new Set(['service','repair','finance','admin','tax'])
const repairOrders=new Set(['service','repair'])
const installed=new Set()
function use(install){
  if(installed.has(install))return
  install()
  installed.add(install)
}
export function startPlatform(role){
  use(ui_feedback)
  window.PlatformUI.useTransport(requestJSON)
  if(role==='service-login'||role==='contract')return
  use(list_sort)
  use(beijing_time)
  if(business.has(role))use(attachments)
  if(media.has(role))use(order_videos)
  if(repairOrders.has(role)||['finance','tax'].includes(role))use(order_communication)
  if(repairOrders.has(role))use(repair_order_delete)
  if(role==='service')use(repair_drafts)
  if(repairOrders.has(role))use(repair_workspace_export)
  use(order_list)
  if(role!=='boss')use(list_pagination)
  use(workspace_compact)
}
