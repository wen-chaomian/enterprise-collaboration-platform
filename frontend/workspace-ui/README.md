# Vue 前端迁移

九个工作台使用 Vue 3、JavaScript、Vue Router、Vite 和 Element Plus。九个工作台均从构建包启动。订单分页、实时同步、客服与维修表单、付款审批和共享下拉框随工作台打包。普通业务请求使用 Axios，订单推送使用浏览器的流式读取。

## 构建与运行

在项目根目录执行：

```sh
npm ci --prefix frontend/workspace-ui
npm run build --prefix frontend/workspace-ui
.venv/bin/python backend/app.py
```

构建结果为 `frontend/workspace-vue.js`、`frontend/workspace-vue.css`，后端直接提供这两个文件。日常启动不运行 Vite、不需要 Node 服务。修改 Vue 源码后重新构建，再刷新浏览器。

## 源码结构

- `src/modules/records/Records.vue`：通过同目录下的 config.js 字段配置复用五处记录表，保留精确金额计算及账号隔离接口。
- `src/modules/finance/Weekly.vue`：财务、财税两处周报，服务端分页与每周序号。
- `src/modules/finance/Tasks.vue`：页面、编辑草稿和保存流程。
- `src/modules/finance/task-model.js`：字段、排序、筛选、保存差异。
- `src/components/ManagedChoice.vue`：保持原可维护下拉选项行为。
- `src/modules/shared/`：知识库、岗位指引、备忘录，共享渲染且保留原账号/端权限。
- `src/modules/purchase/Weekly.vue`：采购周报草稿、提交及看板。
- `src/modules/research/Projects.vue`：共享项目列表、编辑和进展抽屉。
- `src/core/client.js`：共享模块的读写入口；工作台会话负责鉴权和登录失效处理，普通 JSON 请求由 `core/http.js` 中的 Axios 客户端发送。
- `src/main.js` 的工作台入口使用浏览器历史路由。在原地址上挂载对应工作台，并保留已有书签、子模块参数和浏览器前进后退。独立组件的兼容挂载入口仍可使用内存路由。
- `src/modules/workspace/` 管理财务、出纳、采购、研发及财税工作台。客服、维修、Boss 和管理后台分别使用自己的入口组件。
- `src/modules/service/`、`repair/`、`payments/` 与 `admin/` 提供各端的订单、表单、详情与管理页面。既有同步、附件上传、导出及数据库备份服务继续使用原接口。

- `src/modules/service/` 管理客服维修列表、客户档案、线下订单、收款开票和附件表单。页面和业务控制器都在 Vite 构建范围内。
- `src/modules/orders/returns.js` 供客服和维修使用同一套退货列表、编辑、档案与状态处理；财务端使用只读档案。
- `src/core/order-sync.js` 处理订单推送、断线重连、轮询与版本去重。各端负责自己的会话和未保存表单。
- `src/platform/` 提供排序、滚动、图片和视频等浏览器工具。工作台初始化时按端启用。兼容资源由构建脚本从同一份源码生成。

数据库初始化与运行环境见[项目说明](../../README.md)。
