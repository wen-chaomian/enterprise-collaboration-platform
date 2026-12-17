# 本地 Vue 迁移收尾验收（2026-11-09）

## 本轮交付

- 客服维修录单、客户补齐、收费凭证、完整档案、收款筛选与排序由 Vue 组件及响应式状态承接。
- 线下订单表单、合同查看、备注、产品编辑、筛选、日期弹窗、退款及导出按钮使用组件事件；搜索按已确认规则恢复全部范围并同步筛选显示。
- 退货筛选、扣费提交、拒绝、确认收货/完结、物流编辑与删除确认改为组件事件和表单状态。
- 维修录单、检测图片、维修详情、消息和更正表单使用 Vue；显示字段、排序、详情关闭及草稿保护事件由页面组件绑定。
- 付款、单位管理的筛选、账号表单、列表操作和导出由 Vue 接管。
- 图片/视频列表和上传编辑使用共享组件；保留拖入、预览、失败重试和原有数量限制。
- 移除已失效的旧弹层及重复事件绑定。构建产物仍由后端直接提供，日常无需启动 Vite。

JavaScript 控制器继续负责接口调用、业务计算及跨端同步；Vue 负责页面组件及表单状态。浏览器文件选择、原生 dialog、复制、图片缩放和富文本光标操作仍使用 DOM API，这些浏览器工具不是旧工作台脚本加载入口。源码中的旧兼容文件未做整目录删除。

## 验收证据

实际浏览器测试使用临时隔离数据，不写日常业务数据库。九端实际登录、退出、刷新及再次登录通过；页面使用构建资源。研发/财税扩展另通过独立 PostgreSQL 测试。

已通过：

- service_order_page_browser_test.cjs：分页、搜索、并发读取、档案与保存/同步去重。
- service_filters_browser_test.cjs、billing_receipt_sort_browser_test.cjs、module_refresh_browser_test.cjs：筛选、收费排序、模块刷新恢复。
- offline_copy_browser_test.cjs：复制、取消、新建、历史字段及备注更新。
- offline_contract_client_test.cjs、offline_filtered_stats_client_test.cjs：实际 Vue 合同预览、嵌套弹窗、日期校验、附件上传/移除、保存/新建重置；日期/公司/开票筛选、全局搜索、空结果与统计卡片。
- repair_time_columns_browser_test.cjs：显示字段持久化、列/排序同步及保存失败回退。回归曾发现失败时勾选状态未恢复，修复后重跑通过。
- repair_plan_browser_test.cjs、repair_period_browser_test.cjs、supplier_return_tracking_browser_test.cjs：报价方案、时间筛选、寄回单号更正及客服同步。
- return_actions_client_test.cjs、return_receive_client_test.cjs、return_delete_client_test.cjs：退货处理、收货与删除权限/冲突。
- payment_workspaces_browser_test.cjs：跨三角色同步、申请→审核→付款、凭证、发票与草稿保留。
- login_retention_browser_test.cjs、workspace_vue_expansion_browser_test.cjs：九端登录与 PostgreSQL 扩展页面。
- video_drop_browser_test.cjs、media_detail_browser_test.cjs：视频拖入及多图片/视频预览。
- web_routes_test.py：九端资源、显式入口白名单与旧地址边界。
- finance_grid_browser_test.cjs、record_tables_browser_test.cjs：财务共享表格、记录表格回归通过。
- npm test：3 项前端模型测试；生产构建成功。

最终复跑线下合同、线下统计、客服筛选、财务表格、记录表格共 5 项全部通过；随后核对生产构建成功。

两份线下旧测试此前按旧脚本字符串截取执行，出现缺少 ListSort/ensureOfflineForms 错误；现改为实际 Vue 浏览器测试，旧的 12 份附件限制等过期实现断言不再作为当前业务标准。

## 运行与发布状态

仅更新本地前端与测试。刷新浏览器加载新构建；本轮不要求后端重启。未连接、更新或重启线上。
