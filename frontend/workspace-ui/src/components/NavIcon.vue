<script setup>
import {
  Box, Briefcase, Calendar, Clock, Collection, CreditCard, DataAnalysis,
  Document, Download, EditPen, Files, FolderOpened, Guide, List, Memo,
  OfficeBuilding, PriceTag, RefreshLeft, SetUp, Tickets, Tools, User
} from '@element-plus/icons-vue'

defineProps({ name: String })
const icons = {
  repair: Tools, work: Tools, repairs: Tools, repair_orders: Tools,
  offline: Briefcase, offline_orders: Briefcase, returns: RefreshLeft, return_orders: RefreshLeft,
  history: Clock, billing: Tickets, statistics: DataAnalysis, dashboard: DataAnalysis,
  contracts: Files, review: EditPen, import: Download, company: Document, logs: Clock,
  payments: CreditCard, units: OfficeBuilding, companies: OfficeBuilding, tasks: List,
  issues: Box, changes: EditPen, supplier_changes: RefreshLeft, purchase_weekly: Calendar,
  weekly: Calendar, production: SetUp, projects: FolderOpened, memos: Memo,
  'job-guides': Guide, 'knowledge-library': Collection, users: User, sources: Guide,
  brands: PriceTag, ai: SetUp, audit: Clock, updates: Memo, backups: Download
}
</script>
<template><component :is="icons[name] || Document" class="module-nav-icon" aria-hidden="true" focusable="false"/></template>
<style scoped>.module-nav-icon{display:none}</style>
